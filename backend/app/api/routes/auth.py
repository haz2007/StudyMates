from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Cookie, Response, status
from fastapi.responses import JSONResponse

from app.api.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from app.api.deps import MailerDep, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import AppError, error_body
from app.core.mail import send_quietly
from app.schemas.users import (
    LoginRequest,
    MeResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
)
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"], responses=ERROR_RESPONSES)

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, response: Response, session: SessionDep) -> MeResponse:
    """Create an account with one role and log in."""
    user = await auth.register(session, body)
    tokens = auth.issue_tokens(session, user.id)
    await session.commit()
    set_auth_cookies(response, access_token=tokens.access_token, refresh_token=tokens.refresh_token)
    return MeResponse.from_user(user)


@router.post("/login")
async def login(body: LoginRequest, response: Response, session: SessionDep) -> MeResponse:
    user = await auth.authenticate(session, body.email, body.password)
    tokens = auth.issue_tokens(session, user.id)
    await session.commit()
    set_auth_cookies(response, access_token=tokens.access_token, refresh_token=tokens.refresh_token)
    return MeResponse.from_user(user)


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh(session: SessionDep, refresh_token: RefreshCookie = None) -> Response:
    """Exchange the refresh cookie for new cookies. The old refresh token stops working."""
    try:
        if not refresh_token:
            raise auth.invalid_refresh_token()
        tokens = await auth.rotate_refresh_token(session, refresh_token)
    except AppError as exc:
        failed = JSONResponse(
            status_code=exc.status_code, content=error_body(exc.code, exc.message)
        )
        clear_auth_cookies(failed)
        return failed
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    set_auth_cookies(response, access_token=tokens.access_token, refresh_token=tokens.refresh_token)
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(session: SessionDep, refresh_token: RefreshCookie = None) -> Response:
    await auth.logout(session, refresh_token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_auth_cookies(response)
    return response


@router.post("/password-reset/request", status_code=status.HTTP_204_NO_CONTENT)
async def request_password_reset(
    body: PasswordResetRequest,
    session: SessionDep,
    mailer: MailerDep,
    background: BackgroundTasks,
) -> None:
    """Always 204: the answer does not reveal whether the email is registered."""
    email = await auth.request_password_reset(session, body.email)
    if email is not None:
        background.add_task(send_quietly, mailer, email)


@router.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(body: PasswordResetConfirm, session: SessionDep) -> None:
    """Set a new password and log out on every device."""
    await auth.confirm_password_reset(session, body.token, body.password)
