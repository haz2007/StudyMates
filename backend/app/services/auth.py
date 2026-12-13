"""Registration, login, refresh-token rotation, logout and password reset."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

import structlog
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, UnauthorizedError
from app.core.mail import Email, render
from app.core.security import (
    create_access_token,
    dummy_password_hash,
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    verify_password,
)
from app.domain.rules import RuleKind
from app.models import PasswordResetToken, RefreshSession, Role, SchedulingRule, User
from app.models.base import utcnow
from app.schemas.rules import WorkingHoursRule
from app.schemas.users import RegisterRequest
from app.services import audit
from app.services.users import assign_role

logger = structlog.get_logger(__name__)

# Two tabs may refresh at the same moment with the same token. A token replaced this
# recently is rejected, but not treated as stolen.
REFRESH_REUSE_GRACE = timedelta(seconds=30)


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str


def _invalid_credentials() -> UnauthorizedError:
    return UnauthorizedError("invalid_credentials", "Wrong email or password")


def invalid_refresh_token() -> UnauthorizedError:
    return UnauthorizedError("invalid_refresh_token", "The session has ended, please log in")


async def register(session: AsyncSession, data: RegisterRequest) -> User:
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        timezone=data.timezone,
        # A new user has no profiles yet; saying so explicitly spares a lazy load later.
        tutor_profile=None,
        student_profile=None,
        parent_profile=None,
    )
    birth_date = data.birth_date if data.role == Role.STUDENT else None
    assign_role(user, data.role, birth_date=birth_date)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("email_taken", "This email is already registered") from exc

    if data.role is Role.TUTOR and data.working_hours is not None:
        rule = WorkingHoursRule(kind="working_hours", windows=data.working_hours)
        session.add(
            SchedulingRule(
                user_id=user.id,
                kind=RuleKind.WORKING_HOURS,
                hard=True,
                params=rule.params(),
            )
        )

    audit.record(
        session,
        actor_id=user.id,
        action="user.registered",
        entity_type="user",
        entity_id=user.id,
        data={"role": data.role},
    )
    return user


def issue_tokens(
    session: AsyncSession, user_id: UUID, *, family_id: UUID | None = None
) -> IssuedTokens:
    """A short-lived access JWT and a new refresh session. Saved on commit."""
    now = utcnow()
    refresh_token = new_token()
    session.add(
        RefreshSession(
            user_id=user_id,
            family_id=family_id or uuid4(),
            token_hash=hash_token(refresh_token),
            expires_at=now + timedelta(days=get_settings().refresh_token_ttl_days),
        )
    )
    return IssuedTokens(create_access_token(user_id, now), refresh_token)


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password(dummy_password_hash(), password)
        raise _invalid_credentials()
    if not verify_password(user.password_hash, password):
        raise _invalid_credentials()
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


async def _revoke_sessions(session: AsyncSession, *conditions: object) -> None:
    await session.execute(
        update(RefreshSession)
        .where(RefreshSession.revoked_at.is_(None), *conditions)  # type: ignore[arg-type]
        .values(revoked_at=utcnow())
    )


async def rotate_refresh_token(session: AsyncSession, refresh_token: str) -> IssuedTokens:
    current = await session.scalar(
        select(RefreshSession)
        .where(RefreshSession.token_hash == hash_token(refresh_token))
        .with_for_update()
    )
    now = utcnow()
    if current is None or current.expires_at <= now:
        raise invalid_refresh_token()

    if current.revoked_at is not None:
        if now - current.revoked_at > REFRESH_REUSE_GRACE:
            # A replaced token came back: someone may have stolen it. End the whole chain.
            await _revoke_sessions(session, RefreshSession.family_id == current.family_id)
            await session.commit()
            logger.warning("refresh_token_reused", user_id=str(current.user_id))
        raise invalid_refresh_token()

    current.revoked_at = now
    tokens = issue_tokens(session, current.user_id, family_id=current.family_id)
    await session.commit()
    return tokens


async def logout(session: AsyncSession, refresh_token: str | None) -> None:
    if refresh_token:
        await _revoke_sessions(session, RefreshSession.token_hash == hash_token(refresh_token))
        await session.commit()


async def request_password_reset(session: AsyncSession, email: str) -> Email | None:
    """The email to send, or None for an unknown address (the API answers the same)."""
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        return None

    settings = get_settings()
    token = new_token()
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(minutes=settings.password_reset_ttl_minutes),
        )
    )
    audit.record(
        session,
        actor_id=user.id,
        action="user.password_reset_requested",
        entity_type="user",
        entity_id=user.id,
    )
    await session.commit()
    return render(
        "password_reset",
        to=user.email,
        name=user.full_name,
        link=f"{settings.frontend_url}/reset-password?token={token}",
        ttl=str(settings.password_reset_ttl_minutes),
    )


async def confirm_password_reset(session: AsyncSession, token: str, new_password: str) -> None:
    reset = await session.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(token))
        .with_for_update()
    )
    now = utcnow()
    if reset is None or reset.used_at is not None or reset.expires_at <= now:
        raise AppError("invalid_token", "The link is invalid or has expired")

    user = await session.get(User, reset.user_id)
    assert user is not None  # the token is deleted together with its user
    user.password_hash = hash_password(new_password)
    # Every other reset link stops working, and every device is logged out.
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    await _revoke_sessions(session, RefreshSession.user_id == user.id)
    audit.record(
        session,
        actor_id=user.id,
        action="user.password_reset",
        entity_type="user",
        entity_id=user.id,
    )
    await session.commit()
