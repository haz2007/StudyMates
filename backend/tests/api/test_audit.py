from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog
from tests.conftest import ClientFactory
from tests.helpers import accept, invite_student, register


async def test_actions_are_recorded_with_actor(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor, student = make_client(), make_client()
    tutor_me = await register(tutor, "tutor")
    student_me = await register(student, "student")
    await accept(student, await invite_student(tutor))

    entries = (await session.scalars(select(AuditLog).order_by(AuditLog.id))).all()

    assert [(e.action, e.actor_id) for e in entries] == [
        ("user.registered", UUID(tutor_me["id"])),
        ("user.registered", UUID(student_me["id"])),
        ("invitation.created", UUID(tutor_me["id"])),
        ("invitation.accepted", UUID(student_me["id"])),
    ]
    assert entries[0].data == {"role": "tutor"}
    assert entries[-1].on_behalf_of_student_id is None


async def test_acting_for_a_child_is_recorded(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor, parent = make_client(), make_client()
    await register(tutor, "tutor")
    parent_me = await register(parent, "parent")
    child = (await parent.post("/api/children", json={"full_name": "Маша"})).json()

    await accept(parent, await invite_student(tutor), student_id=child["id"])

    entry = await session.scalar(select(AuditLog).where(AuditLog.action == "invitation.accepted"))
    assert entry is not None
    assert entry.actor_id == UUID(parent_me["id"])
    assert entry.on_behalf_of_student_id == UUID(child["id"])
