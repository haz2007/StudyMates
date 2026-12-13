from datetime import timedelta
from hmac import compare_digest
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.config import get_settings
from app.core.errors import ConflictError, ForbiddenError
from app.core.security import hash_token, new_token
from app.models import User
from app.models.base import utcnow

router = APIRouter(prefix="/notifications", tags=["notifications"], responses=ERROR_RESPONSES)
Channel = Literal["off", "email", "telegram"]


class PreferencesIn(BaseModel):
    channel: Channel


class PreferencesOut(PreferencesIn):
    telegram_available: bool
    telegram_connected: bool


class TelegramLinkOut(BaseModel):
    url: str


class TelegramChat(BaseModel):
    id: int
    type: str


class TelegramMessage(BaseModel):
    chat: TelegramChat
    text: str | None = None


class TelegramUpdate(BaseModel):
    message: TelegramMessage | None = None


def preferences(user: User) -> PreferencesOut:
    return PreferencesOut.model_validate(
        {
            "channel": user.notification_channel,
            "telegram_available": get_settings().telegram_configured,
            "telegram_connected": user.telegram_chat_id is not None,
        }
    )


async def locked_user(session: SessionDep, user: CurrentUser) -> User:
    return (
        await session.scalars(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()


@router.get("/preferences")
async def get_preferences(user: CurrentUser) -> PreferencesOut:
    return preferences(user)


@router.put("/preferences")
async def set_preferences(
    body: PreferencesIn, session: SessionDep, user: CurrentUser
) -> PreferencesOut:
    row = await locked_user(session, user)
    if body.channel == "telegram" and (
        not get_settings().telegram_configured or row.telegram_chat_id is None
    ):
        raise ConflictError("telegram_not_linked", "Link your Telegram account first")
    row.notification_channel = body.channel
    await session.commit()
    return preferences(row)


@router.post("/telegram/link")
async def telegram_link(session: SessionDep, user: CurrentUser) -> TelegramLinkOut:
    settings = get_settings()
    if not settings.telegram_configured:
        raise ConflictError("telegram_unavailable", "Telegram bot is not configured")
    row = await locked_user(session, user)
    if row.telegram_chat_id is not None:
        raise ConflictError("telegram_already_linked", "Telegram is already connected")
    token = new_token()
    row.telegram_link_digest = hash_token(token)
    row.telegram_link_expires_at = utcnow() + timedelta(minutes=10)
    await session.commit()
    return TelegramLinkOut(url=f"https://t.me/{settings.telegram_bot_username}?start={token}")


@router.delete("/telegram/link")
async def disconnect(session: SessionDep, user: CurrentUser) -> PreferencesOut:
    row = await locked_user(session, user)
    row.telegram_chat_id = None
    row.telegram_link_digest = None
    row.telegram_link_expires_at = None
    if row.notification_channel == "telegram":
        row.notification_channel = "off"
    await session.commit()
    return preferences(row)


@router.post("/telegram/webhook", status_code=204)
async def telegram_webhook(
    update: TelegramUpdate,
    session: SessionDep,
    secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
) -> Response:
    settings = get_settings()
    if (
        not settings.telegram_configured
        or settings.telegram_webhook_secret is None
        or not compare_digest(
            (secret or "").encode(), settings.telegram_webhook_secret.get_secret_value().encode()
        )
    ):
        raise ForbiddenError("telegram_webhook", "Invalid webhook secret")

    message = update.message
    if message is None or message.chat.type != "private" or not 0 < message.chat.id < 2**52:
        return Response(status_code=204)
    parts = (message.text or "").split()
    if len(parts) != 2 or parts[0] != "/start" or len(parts[1]) != 43:
        return Response(status_code=204)
    row = await session.scalar(
        select(User)
        .where(
            User.telegram_link_digest == hash_token(parts[1]),
            User.telegram_link_expires_at > utcnow(),
            User.telegram_chat_id.is_(None),
        )
        .with_for_update()
    )
    if row is not None:
        row.telegram_chat_id = message.chat.id
        row.telegram_link_digest = None
        row.telegram_link_expires_at = None
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
    return Response(status_code=204)
