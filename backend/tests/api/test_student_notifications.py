from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.mail import MemoryMailer
from app.services import notifications
from tests.api.test_lessons import at, book, linked
from tests.conftest import ClientFactory

PREFS = "/api/notifications/preferences"


async def test_student_opt_in_and_opt_out_of_email(
    make_client: ClientFactory, mailer: MemoryMailer
) -> None:
    tutor, student, tutoring = await linked(make_client)
    initial = len(mailer.outbox)

    assert (await student.get(PREFS)).json()["channel"] == "off"
    assert (await book(tutor, tutoring, at(10))).status_code == 201
    assert len(mailer.outbox) == initial

    assert (await student.put(PREFS, json={"channel": "email"})).json()["channel"] == "email"
    assert (await book(tutor, tutoring, at(11))).status_code == 201
    assert len(mailer.outbox) == initial + 1
    me = (await student.get("/api/me")).json()
    assert mailer.outbox[-1].to == me["email"]
    assert "/app/student?tab=lessons" in mailer.outbox[-1].body

    assert (await student.put(PREFS, json={"channel": "off"})).json()["channel"] == "off"
    assert (await book(tutor, tutoring, at(12))).status_code == 201
    assert len(mailer.outbox) == initial + 1


async def test_telegram_links_via_private_webhook_and_delivers_only_to_the_chosen_channel(
    make_client: ClientFactory, mailer: MemoryMailer, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr("123456:test"))
    monkeypatch.setattr(settings, "telegram_bot_username", "TestStudyMatesBot")
    monkeypatch.setattr(settings, "telegram_webhook_secret", SecretStr("webhook-test"))
    sent: list[tuple[int, str]] = []

    def send(_: str, chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(notifications, "_send_telegram", send)
    tutor, student, tutoring = await linked(make_client)
    initial = len(mailer.outbox)
    assert (await student.put(PREFS, json={"channel": "telegram"})).status_code == 409
    link_path = "/api/notifications/telegram/link"
    link = (await student.post(link_path)).json()["url"]
    token = parse_qs(urlsplit(link).query)["start"][0]
    webhook = "/api/notifications/telegram/webhook"
    update = {"message": {"chat": {"id": 12345, "type": "private"}, "text": f"/start {token}"}}
    assert (await tutor.post(webhook, json=update)).status_code == 403
    headers = {"X-Telegram-Bot-Api-Secret-Token": "webhook-test"}
    assert (await tutor.post(webhook, json=update, headers=headers)).status_code == 204
    assert (await student.get(PREFS)).json()["telegram_connected"] is True
    assert (await student.get(PREFS)).json()["channel"] == "off"
    assert (await student.put(PREFS, json={"channel": "telegram"})).status_code == 200
    assert (await book(tutor, tutoring, at(10))).status_code == 201
    assert len(mailer.outbox) == initial
    assert len(sent) == 1
    assert sent[0][0] == 12345
    assert "/app/student?tab=lessons" in sent[0][1]
    assert (await student.delete(link_path)).json()["channel"] == "off"
    assert (await tutor.post(webhook, json=update, headers=headers)).status_code == 204
    assert (await student.get(PREFS)).json()["telegram_connected"] is False
