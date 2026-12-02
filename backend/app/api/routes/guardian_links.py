from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.schemas.students import UpdateGuardianLinkRequest
from app.services import guardians

router = APIRouter(prefix="/guardian-links", tags=["guardians"], responses=ERROR_RESPONSES)


@router.post("/{link_id}/consent", status_code=status.HTTP_204_NO_CONTENT)
async def consent(link_id: UUID, user: CurrentUser, session: SessionDep) -> None:
    """An adult student allows a parent to see their data."""
    await guardians.consent(session, user, link_id)


@router.patch("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_permissions(
    link_id: UUID, body: UpdateGuardianLinkRequest, user: CurrentUser, session: SessionDep
) -> None:
    await guardians.update_permissions(session, user, link_id, body.permissions.to_set())


@router.delete("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke(link_id: UUID, user: CurrentUser, session: SessionDep) -> None:
    """The student removes a parent, or a parent leaves (or cancels their request)."""
    await guardians.revoke(session, user, link_id)
