from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import CurrentUser, MailerDep, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.mail import send_quietly
from app.models.base import utcnow
from app.schemas.invitations import (
    AcceptInvitationRequest,
    AcceptInvitationResult,
    InvitationCreate,
    InvitationCreated,
    InvitationOut,
    InvitationPreview,
    InvitationTokenRequest,
    StudentInvitationCreate,
    invitation_out,
    invitation_preview,
)
from app.services import invitations

router = APIRouter(prefix="/invitations", tags=["invitations"], responses=ERROR_RESPONSES)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_invitation(
    body: InvitationCreate,
    user: CurrentUser,
    session: SessionDep,
    mailer: MailerDep,
    background: BackgroundTasks,
) -> InvitationCreated:
    """A tutor invites a student, or a tutor/student invites a parent."""
    if isinstance(body, StudentInvitationCreate):
        invitation, url, email = await invitations.create_student_invitation(session, user, body)
    else:
        invitation, url, email = await invitations.create_guardian_invitation(session, user, body)
    if email is not None:
        background.add_task(send_quietly, mailer, email)
    return InvitationCreated(invitation=invitation_out(invitation, utcnow()), url=url)


@router.get("")
async def list_invitations(user: CurrentUser, session: SessionDep) -> list[InvitationOut]:
    """Invitations the current user has sent, newest first."""
    now = utcnow()
    return [invitation_out(item, now) for item in await invitations.list_invitations(session, user)]


@router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(invitation_id: UUID, user: CurrentUser, session: SessionDep) -> None:
    await invitations.revoke_invitation(session, user, invitation_id)


@router.post("/{invitation_id}/resend")
async def resend_invitation(
    invitation_id: UUID,
    user: CurrentUser,
    session: SessionDep,
    mailer: MailerDep,
    background: BackgroundTasks,
) -> InvitationCreated:
    """A new link for an invitation not accepted yet, mailed again if it has an email.

    The old link stops working; an expired invitation gets a new term.
    """
    invitation, url, email = await invitations.resend_invitation(session, user, invitation_id)
    if email is not None:
        background.add_task(send_quietly, mailer, email)
    return InvitationCreated(invitation=invitation_out(invitation, utcnow()), url=url)


# The token travels in the body, not in the URL: URLs end up in access logs.
@router.post("/lookup")
async def lookup_invitation(body: InvitationTokenRequest, session: SessionDep) -> InvitationPreview:
    """Who invites whom and on what terms. Works without logging in."""
    invitation = await invitations.find_by_token(session, body.token)
    return invitation_preview(invitation, utcnow())


@router.post("/accept")
async def accept_invitation(
    body: AcceptInvitationRequest, user: CurrentUser, session: SessionDep
) -> AcceptInvitationResult:
    return await invitations.accept(session, user, body.token, body.student_id)
