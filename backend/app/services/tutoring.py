from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import ConflictError, NotFoundError
from app.domain.permissions import Action, TutoringFacts, can
from app.models import Role, TutorStudent, User
from app.schemas.students import UpdateTutoringRequest
from app.services import audit, students
from app.services.access import require, role_required


def tutoring_not_found() -> NotFoundError:
    return NotFoundError("tutoring_not_found", "Tutor-student link not found")


def already_linked() -> ConflictError:
    return ConflictError(
        "already_linked", "This student already studies this subject with the tutor"
    )


async def list_tutor_students(session: AsyncSession, actor: User) -> Sequence[TutorStudent]:
    if actor.tutor_profile is None:
        raise role_required(Role.TUTOR)
    rows = await session.scalars(
        select(TutorStudent)
        .where(TutorStudent.tutor_id == actor.id)
        .options(selectinload(TutorStudent.student))
        .order_by(TutorStudent.created_at)
    )
    return rows.all()


async def update_tutoring(
    session: AsyncSession, actor: User, tutoring_id: UUID, data: UpdateTutoringRequest
) -> TutorStudent:
    tutoring = await session.get(TutorStudent, tutoring_id)
    if tutoring is None:
        raise tutoring_not_found()
    student = await students.load_student(session, tutoring.student_id)
    assert student is not None
    resource = TutoringFacts(tutor_id=tutoring.tutor_id, student=students.facts_for(student))
    require(
        actor.id,
        Action.TUTORING_EDIT,
        resource,
        visible=can(actor.id, Action.TUTORING_VIEW, resource),
        not_found=tutoring_not_found(),
    )

    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "format" in changes:
        changes["lesson_format"] = changes.pop("format")
    for field, value in changes.items():
        setattr(tutoring, field, value)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise already_linked() from exc

    audit.record(
        session,
        actor_id=actor.id,
        action="tutoring.updated",
        entity_type="tutoring",
        entity_id=tutoring.id,
        data=data.model_dump(mode="json", exclude_unset=True, exclude_none=True),
    )
    await session.commit()
    updated = await session.scalar(
        select(TutorStudent)
        .where(TutorStudent.id == tutoring.id)
        .options(selectinload(TutorStudent.student))
        .execution_options(populate_existing=True)
    )
    assert updated is not None
    return updated
