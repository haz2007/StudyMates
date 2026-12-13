"""Deliver opt-in activity notices for students after the related write commits."""

import asyncio
import json
import ssl
from functools import lru_cache
from urllib.request import Request, urlopen
from uuid import UUID

import certifi
import structlog

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.mail import Mailer, render
from app.models import StudentProfile, User

logger = structlog.get_logger(__name__)


@lru_cache
def _tls_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())


def _send_telegram(token: str, chat_id: int, text: str) -> None:
    request = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=8, context=_tls_context()) as response:
        if not json.load(response).get("ok"):
            raise RuntimeError("Telegram rejected the message")


async def notify_student(mailer: Mailer, student_id: UUID, actor_id: UUID, section: str) -> None:
    try:
        async with get_sessionmaker()() as session:
            student = await session.get(StudentProfile, student_id)
            if student is None or student.user_id is None or student.user_id == actor_id:
                return
            user = await session.get(User, student.user_id)
            if user is None or user.notification_channel == "off":
                return
            channel, email, chat_id = user.notification_channel, user.email, user.telegram_chat_id

        settings = get_settings()
        url = settings.frontend_url.rstrip("/") + section
        # The authenticated page holds the actual names, dates, and homework.
        message = render("student_activity", email, url=url)
        if channel == "email":
            await mailer.send(message)
        elif channel == "telegram" and chat_id is not None and settings.telegram_configured:
            assert settings.telegram_bot_token is not None
            token = settings.telegram_bot_token.get_secret_value()
            await asyncio.to_thread(_send_telegram, token, chat_id, message.body)
    except Exception as error:
        # Some transport errors include URLs or recipient addresses in their messages.
        logger.warning("student_notification_failed", error_type=type(error).__name__)
