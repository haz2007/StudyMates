from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.schemas.users import AddRoleRequest, MeResponse, UpdateMeRequest
from app.services import users

router = APIRouter(prefix="/me", tags=["me"], responses=ERROR_RESPONSES)


@router.get("")
async def get_me(user: CurrentUser) -> MeResponse:
    return MeResponse.from_user(user)


@router.patch("")
async def update_me(body: UpdateMeRequest, user: CurrentUser, session: SessionDep) -> MeResponse:
    await users.update_me(session, user, body)
    return MeResponse.from_user(user)


@router.post("/roles")
async def add_role(body: AddRoleRequest, user: CurrentUser, session: SessionDep) -> MeResponse:
    """Become a tutor, a student or a parent in addition to the current roles."""
    await users.add_role(session, user, body.role, birth_date=body.birth_date)
    return MeResponse.from_user(user)
