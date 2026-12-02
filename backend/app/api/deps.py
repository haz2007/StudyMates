from typing import Annotated

from fastapi import Depends, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import ACCESS_COOKIE
from app.core.db import get_session
from app.core.errors import UnauthorizedError
from app.core.mail import Mailer, get_mailer
from app.core.security import decode_access_token
from app.models import User

SessionDep = Annotated[AsyncSession, Depends(get_session)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]

# Declared as a security scheme so OpenAPI docs show which endpoints need a login.
_access_cookie = APIKeyCookie(name=ACCESS_COOKIE, auto_error=False)


async def get_current_user(
    session: SessionDep, token: Annotated[str | None, Security(_access_cookie)]
) -> User:
    user_id = decode_access_token(token) if token else None
    user = await session.get(User, user_id) if user_id else None
    if user is None:
        raise UnauthorizedError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
