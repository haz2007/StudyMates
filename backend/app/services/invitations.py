"""One-time invitation links: tutor → student, tutor or student → parent."""

from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.mail import Email, render
from app.core.security import hash_token, new_token
from app.domain.permissions import Action
from app.models import (
    GuardianLink,
    Invitation,
    InvitationKind,
    InvitationStatus,
    Role,
    StudentProfile,
    TutorStudent,
    User,
)
from app.models.base import utcnow
from app.schemas.invitations import (
    AcceptInvitationResult,
    GuardianInvitationCreate,
    StudentInvitationCreate,
    StudentTerms,
)
from app.schemas.students import GuardianPermissions
from app.services import audit, students
from app.services.access import role_required
from app.services.tutoring import already_linked
from app.services.users import assign_role

MAX_LISTED = 100


def invitation_not_found() -> NotFoundError:
    return NotFoundError("invitation_not_found", "Invitation not found")


def invitation_url(token: str) -> str:
    return f"{get_settings().frontend_url}/invite/{token}"


def _new_invitation(
    actor: User,
    kind: InvitationKind,
    *,
    email: str | None,
    terms: dict[str, object],
    student: StudentProfile | None = None,
) -> tuple[Invitation, str]:
    token = new_token()
    invitation = Invitation(
        kind=kind,
        token_hash=hash_token(token),
        created_by_id=actor.id,
        email=email,
        terms=terms,
        student=student,
        expires_at=utcnow() + timedelta(days=get_settings().invitation_ttl_days),
    )
    return invitation, token


def _letter(invitation: Invitation, actor: User, url: str) -> Email | None:
    """The letter with the link, when the invitation has an email."""
    if not invitation.email:
        return None
    ttl = str(get_settings().invitation_ttl_days)
    if invitation.kind == InvitationKind.STUDENT:
        return render(
            "invitation_student",
            to=invitation.email,
            inviter=actor.full_name,
            subject=str(invitation.terms.get("subject", "")),
            link=url,
            ttl=ttl,
        )
    return render(
        "invitation_guardian",
        to=invitation.email,
        inviter=actor.full_name,
        student=invitation.student.full_name if invitation.student else "",
        link=url,
        ttl=ttl,
    )


async def _save(session: AsyncSession, actor: User, invitation: Invitation) -> None:
    session.add(invitation)
    await session.flush()
    audit.record(
        session,
        actor_id=actor.id,
        action="invitation.created",
        entity_type="invitation",
        entity_id=invitation.id,
        on_behalf_of_student_id=invitation.student_id,
        data={"kind": invitation.kind},
    )
    await session.commit()


async def create_student_invitation(
    session: AsyncSession, actor: User, data: StudentInvitationCreate
) -> tuple[Invitation, str, Email | None]:
    if actor.tutor_profile is None:
        raise role_required(Role.TUTOR)
    terms = data.model_dump(mode="json", include={*StudentTerms.model_fields, "student_name"})
    invitation, token = _new_invitation(
        actor, InvitationKind.STUDENT, email=data.email, terms=terms
    )
    await _save(session, actor, invitation)
    url = invitation_url(token)
    return invitation, url, _letter(invitation, actor, url)


async def create_guardian_invitation(
    session: AsyncSession, actor: User, data: GuardianInvitationCreate
) -> tuple[Invitation, str, Email | None]:
    student, _ = await students.get_student_for(
        session, actor.id, data.student_id, Action.STUDENT_INVITE_GUARDIAN
    )
    invitation, token = _new_invitation(
        actor,
        InvitationKind.GUARDIAN,
        email=data.email,
        terms={"permissions": data.permissions.model_dump()},
        student=student,
    )
    await _save(session, actor, invitation)
    url = invitation_url(token)
    return invitation, url, _letter(invitation, actor, url)


async def list_invitations(session: AsyncSession, actor: User) -> Sequence[Invitation]:
    rows = await session.scalars(
        select(Invitation)
        .where(Invitation.created_by_id == actor.id)
        .options(selectinload(Invitation.student))
        .order_by(Invitation.created_at.desc())
        .limit(MAX_LISTED)
    )
    return rows.all()


async def revoke_invitation(session: AsyncSession, actor: User, invitation_id: UUID) -> None:
    invitation = await session.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id, Invitation.created_by_id == actor.id)
        .with_for_update()
    )
    if invitation is None:
        raise invitation_not_found()
    match invitation.status_at(utcnow()):
        case InvitationStatus.ACCEPTED:
            raise ConflictError("invitation_used", "This invitation has already been accepted")
        case InvitationStatus.REVOKED:
            return
    invitation.revoked_at = utcnow()
    audit.record(
        session,
        actor_id=actor.id,
        action="invitation.revoked",
        entity_type="invitation",
        entity_id=invitation.id,
    )
    await session.commit()


async def resend_invitation(
    session: AsyncSession, actor: User, invitation_id: UUID
) -> tuple[Invitation, str, Email | None]:
    """A new link for an invitation nobody has accepted yet, and the letter again.

    The old link stops working; an expired invitation gets a new term. Accepted and
    cancelled ones are refused.
    """
    invitation = await session.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id, Invitation.created_by_id == actor.id)
        .options(selectinload(Invitation.student))
        .with_for_update()
    )
    if invitation is None:
        raise invitation_not_found()
    match invitation.status_at(utcnow()):
        case InvitationStatus.ACCEPTED:
            raise ConflictError("invitation_used", "This invitation has already been accepted")
        case InvitationStatus.REVOKED:
            raise ConflictError("invitation_revoked", "This invitation has been cancelled")
    token = new_token()
    invitation.token_hash = hash_token(token)
    invitation.expires_at = utcnow() + timedelta(days=get_settings().invitation_ttl_days)
    url = invitation_url(token)
    letter = _letter(invitation, actor, url)
    audit.record(
        session,
        actor_id=actor.id,
        action="invitation.resent",
        entity_type="invitation",
        entity_id=invitation.id,
        on_behalf_of_student_id=invitation.student_id,
    )
    await session.commit()
    return invitation, url, letter


async def find_by_token(session: AsyncSession, token: str) -> Invitation:
    invitation = await session.scalar(
        select(Invitation)
        .where(Invitation.token_hash == hash_token(token))
        .options(selectinload(Invitation.created_by), selectinload(Invitation.student))
    )
    if invitation is None:
        raise invitation_not_found()
    return invitation


async def accept(
    session: AsyncSession, actor: User, token: str, student_id: UUID | None
) -> AcceptInvitationResult:
    # FOR UPDATE: two people opening the same link at once cannot both accept it.
    invitation = await session.scalar(
        select(Invitation).where(Invitation.token_hash == hash_token(token)).with_for_update()
    )
    if invitation is None:
        raise invitation_not_found()
    match invitation.status_at(utcnow()):
        case InvitationStatus.ACCEPTED:
            raise ConflictError("invitation_used", "This invitation has already been accepted")
        case InvitationStatus.EXPIRED:
            raise AppError(
                "invitation_expired",
                "This invitation has expired",
                status_code=status.HTTP_410_GONE,
            )
        case InvitationStatus.REVOKED:
            raise AppError(
                "invitation_revoked",
                "This invitation was cancelled",
                status_code=status.HTTP_410_GONE,
            )
    if invitation.created_by_id == actor.id:
        raise AppError("own_invitation", "You cannot accept your own invitation")

    if invitation.kind == InvitationKind.STUDENT:
        result = await _accept_as_student(session, actor, invitation, student_id)
    else:
        result = await _accept_as_guardian(session, actor, invitation)

    invitation.accepted_at = utcnow()
    invitation.accepted_by_id = actor.id
    await session.commit()
    return result


async def _accept_as_student(
    session: AsyncSession, actor: User, invitation: Invitation, student_id: UUID | None
) -> AcceptInvitationResult:
    terms = StudentTerms.model_validate(invitation.terms)
    if student_id is None:
        if actor.student_profile is None:
            assign_role(actor, Role.STUDENT)
            await session.flush()
        assert actor.student_profile is not None
        student_id = actor.student_profile.id
    else:
        # A parent accepts for a child they manage.
        await students.get_student_for(session, actor.id, student_id, Action.STUDENT_EDIT)
    on_behalf_of = (
        None if actor.student_profile and actor.student_profile.id == student_id else student_id
    )

    exists = await session.scalar(
        select(TutorStudent.id).where(
            TutorStudent.tutor_id == invitation.created_by_id,
            TutorStudent.student_id == student_id,
            TutorStudent.subject == terms.subject,
        )
    )
    if exists:
        raise already_linked()

    tutoring = TutorStudent(
        tutor_id=invitation.created_by_id,
        student_id=student_id,
        subject=terms.subject,
        price_kopecks=terms.price_kopecks,
        duration_minutes=terms.duration_minutes,
        lesson_format=terms.format,
    )
    session.add(tutoring)
    await session.flush()
    audit.record(
        session,
        actor_id=actor.id,
        action="invitation.accepted",
        entity_type="invitation",
        entity_id=invitation.id,
        on_behalf_of_student_id=on_behalf_of,
        data={"kind": invitation.kind, "tutoring_id": str(tutoring.id)},
    )
    return AcceptInvitationResult(
        kind=invitation.kind, student_id=student_id, tutoring_id=tutoring.id
    )


async def _accept_as_guardian(
    session: AsyncSession, actor: User, invitation: Invitation
) -> AcceptInvitationResult:
    assert invitation.student_id is not None
    student = await students.load_student(session, invitation.student_id)
    assert student is not None
    if student.user_id == actor.id:
        raise AppError("own_invitation", "A student cannot be their own guardian")

    link = next((item for item in student.guardian_links if item.guardian_id == actor.id), None)
    if link is not None and link.active:
        raise ConflictError("already_linked", "You are already a guardian of this student")
    if actor.parent_profile is None:
        assign_role(actor, Role.PARENT)
    if link is None:
        link = GuardianLink(guardian_id=actor.id, student_id=student.id)
        session.add(link)
    link.revoked_at = None
    link.set_permissions(
        GuardianPermissions.model_validate(invitation.terms["permissions"]).to_set()
    )
    # Invited by the student themselves: that is their consent.
    link.consented_at = utcnow() if invitation.created_by_id == student.user_id else None
    await session.flush()

    audit.record(
        session,
        actor_id=actor.id,
        action="invitation.accepted",
        entity_type="invitation",
        entity_id=invitation.id,
        data={"kind": invitation.kind, "guardian_link_id": str(link.id)},
    )
    return AcceptInvitationResult(
        kind=invitation.kind, student_id=student.id, guardian_link_id=link.id
    )
