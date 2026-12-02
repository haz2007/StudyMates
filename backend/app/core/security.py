"""Passwords, JWT access tokens and opaque one-time tokens."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"


@lru_cache
def _hasher() -> PasswordHasher:
    if get_settings().app_env == "test":
        # Hashing on purpose is slow; tests register hundreds of users.
        return PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
    return PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher().verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher().check_needs_rehash(password_hash)


@lru_cache
def dummy_password_hash() -> str:
    """Checked when the email is unknown, so a login takes the same time either way."""
    return hash_password(secrets.token_urlsafe(16))


def create_access_token(user_id: UUID, now: datetime | None = None) -> str:
    settings = get_settings()
    issued_at = now or datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "typ": ACCESS_TOKEN_TYPE,
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> UUID | None:
    """The user id from a valid, unexpired access token; None for anything else."""
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "typ"]},
        )
    except jwt.PyJWTError:
        return None
    if payload["typ"] != ACCESS_TOKEN_TYPE:
        return None
    try:
        return UUID(payload["sub"])
    except (TypeError, ValueError):
        return None


def new_token() -> str:
    """A random URL-safe token for refresh sessions, invitations and password resets."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Tokens are stored hashed: a database leak does not leak working links."""
    return hashlib.sha256(token.encode()).hexdigest()
