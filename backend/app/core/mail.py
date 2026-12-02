"""Outgoing email. Locally every message lands in Mailpit (http://localhost:8025)."""

from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from string import Template
from typing import Protocol

import aiosmtplib
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "emails"


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


class Mailer(Protocol):
    async def send(self, email: Email) -> None: ...


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send(self, email: Email) -> None:
        settings = self._settings
        message = EmailMessage()
        message["From"] = settings.mail_from
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body)
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
            start_tls=settings.smtp_starttls,
            timeout=10,
        )


class MemoryMailer:
    """Keeps messages in a list: used by tests instead of SMTP."""

    def __init__(self) -> None:
        self.outbox: list[Email] = []

    async def send(self, email: Email) -> None:
        self.outbox.append(email)


def get_mailer() -> Mailer:
    """FastAPI dependency; tests override it with MemoryMailer."""
    return SmtpMailer(get_settings())


def render(template: str, to: str, **values: str) -> Email:
    """Render app/emails/<template>.txt: the first line is the subject, the rest the body."""
    text = (TEMPLATES_DIR / f"{template}.txt").read_text(encoding="utf-8")
    subject, _, body = Template(text).substitute(values).partition("\n")
    return Email(to=to, subject=subject.strip(), body=body.lstrip("\n"))


async def send_quietly(mailer: Mailer, email: Email) -> None:
    """A failed email must not fail the request that triggered it; it is logged instead."""
    try:
        await mailer.send(email)
    except Exception:
        logger.exception("email_send_failed", subject=email.subject)
