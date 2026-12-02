"""Loading a student with everything the permission rules need, and changing it."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import ConflictError, NotFoundError
from app.domain.permissions import Action, StudentFacts, can
from app.models import GuardianLink, Role, StudentProfile, TutorStudent, User
from app.models.base import utcnow
from app.schemas.students import CreateChildRequest, UpdateStudentRequest
from app.services import audit
from app.services.access import require, role_required


def student_not_found() -> NotFoundError:
    return NotFoundError("student_not_found", "Student not found")


def _student_query() -> Select[StudentProfile]:
    return select(StudentProfile).options(
        selectinload(StudentProfile.tutorings).selectinload(TutorStudent.tutor),
        selectinload(StudentProfile.guardian_links).selectinload(GuardianLink.guardian),
    )


def facts_for(student: StudentProfile) -> StudentFacts:
    """Expects `tutorings` and `guardian_links` to be loaded."""
    return StudentFacts(
        student_id=student.id,
        user_id=student.user_id,
        birth_date=student.birth_date,
        tutor_ids=frozenset(tutoring.tutor_id for tutoring in student.tutorings),
        guardians=tuple(link.to_access() for link in student.guardian_links),
        today=utcnow().date(),
    )


async def load_student(session: AsyncSession, student_id: UUID) -> StudentProfile | None:
    # populate_existing: re-read links changed earlier in the same session.
    return await session.scalar(
        _student_query()
        .where(StudentProfile.id == student_id)
        .execution_options(populate_existing=True)
    )


async def load_students(
    session: AsyncSession, student_ids: Sequence[UUID]
) -> dict[UUID, StudentProfile]:
    rows = await session.scalars(
        _student_query()
        .where(StudentProfile.id.in_(student_ids))
        .execution_options(populate_existing=True)
    )
    return {student.id: student for student in rows}


async def get_student_for(
    session: AsyncSession, actor_id: UUID, student_id: UUID, action: Action = Action.STUDENT_VIEW
) -> tuple[StudentProfile, StudentFacts]:
    student = await load_student(session, student_id)
    if student is None:
        raise student_not_found()
    facts = facts_for(student)
    visible = can(actor_id, Action.STUDENT_VIEW, facts)
    require(actor_id, action, facts, visible=visible, not_found=student_not_found())
    return student, facts


def change_birth_date(student: StudentProfile, birth_date: date | None, *, actor_id: UUID) -> None:
    """Age decides whether parents need consent, so a student cannot make themselves
    an adult while parents are linked. Expects `guardian_links` to be loaded."""
    has_guardians = any(link.active for link in student.guardian_links)
    changing_own = student.user_id == actor_id and student.birth_date is not None
    if changing_own and has_guardians and birth_date != student.birth_date:
        raise ConflictError(
            "birth_date_locked", "The birth date cannot be changed while parents are linked"
        )
    student.birth_date = birth_date


async def update_student(
    session: AsyncSession, actor: User, student_id: UUID, data: UpdateStudentRequest
) -> None:
    student, _ = await get_student_for(session, actor.id, student_id, Action.STUDENT_EDIT)
    fields = data.model_fields_set
    if data.full_name is not None:
        student.full_name = data.full_name
        if student.user_id == actor.id:
            actor.full_name = data.full_name
    if "birth_date" in fields:
        change_birth_date(student, data.birth_date, actor_id=actor.id)

    audit.record(
        session,
        actor_id=actor.id,
        action="student.updated",
        entity_type="student",
        entity_id=student.id,
        on_behalf_of_student_id=student.id if student.user_id != actor.id else None,
        data={"fields": sorted(fields)},
    )
    await session.commit()


async def create_child(session: AsyncSession, actor: User, data: CreateChildRequest) -> UUID:
    """A child without an account; the parent gets full access and manages them."""
    if actor.parent_profile is None:
        raise role_required(Role.PARENT)
    student = StudentProfile(full_name=data.full_name, birth_date=data.birth_date)
    session.add(student)
    session.add(GuardianLink(guardian_id=actor.id, student=student))
    await session.flush()
    audit.record(
        session,
        actor_id=actor.id,
        action="student.created",
        entity_type="student",
        entity_id=student.id,
        on_behalf_of_student_id=student.id,
        data={"managed": True},
    )
    await session.commit()
    return student.id


async def list_children(
    session: AsyncSession, actor: User
) -> list[tuple[GuardianLink, StudentProfile, StudentFacts]]:
    links = (
        await session.scalars(
            select(GuardianLink)
            .where(GuardianLink.guardian_id == actor.id, GuardianLink.revoked_at.is_(None))
            .order_by(GuardianLink.created_at)
        )
    ).all()
    students = await load_students(session, [link.student_id for link in links])
    result = []
    for link in links:
        student = students[link.student_id]
        result.append((link, student, facts_for(student)))
    return result
