"""Deliver opt-in activity notices after the related write commits."""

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
from app.domain.permissions import GuardianPermission
from app.models import User
from app.services import students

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


SECTIONS = {
    GuardianPermission.SCHEDULE: ("lessons", "/app/lessons"),
    GuardianPermission.HOMEWORK: ("homework", "/app/lessons?tab=review"),
    GuardianPermission.FINANCE: ("payments", "/app/lessons?section=payments"),
}


async def notify_participants(
    mailer: Mailer,
    student_id: UUID,
    tutor_id: UUID,
    actor_id: UUID,
    permission: GuardianPermission,
) -> None:
    tab, tutor_path = SECTIONS[permission]
    try:
        async with get_sessionmaker()() as session:
            student = await students.load_student(session, student_id)
            if student is None:
                return
            facts = students.facts_for(student)
            recipients = {tutor_id: tutor_path}
            for guardian in facts.guardians:
                if permission in guardian.permissions and facts.guardian_link_grants_access(
                    guardian
                ):
                    recipients[guardian.guardian_id] = f"/app/students/{student_id}?tab={tab}"
            if student.user_id is not None:
                recipients[student.user_id] = f"/app/student?tab={tab}"
            recipients.pop(actor_id, None)
            targets = []
            for user_id, section in recipients.items():
                user = await session.get(User, user_id)
                if user is not None and user.notification_channel != "off":
                    targets.append(
                        (user.notification_channel, user.email, user.telegram_chat_id, section)
                    )
    except Exception as error:
        logger.warning("notification_recipients_failed", error_type=type(error).__name__)
        return

    settings = get_settings()
    for channel, email, chat_id, section in targets:
        try:
            url = settings.frontend_url.rstrip("/") + section
            message = render("student_activity", email, url=url)
            if channel == "email":
                await mailer.send(message)
            elif channel == "telegram" and chat_id is not None and settings.telegram_configured:
                assert settings.telegram_bot_token is not None
                token = settings.telegram_bot_token.get_secret_value()
                await asyncio.to_thread(_send_telegram, token, chat_id, message.body)
        except Exception as error:
            logger.warning("activity_notification_failed", error_type=type(error).__name__)
