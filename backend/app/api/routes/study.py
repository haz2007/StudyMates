from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.domain.permissions import Action, GuardianPermission
from app.models import Lesson, LessonEntry, LessonEntryKind, LessonStatus, TutorStudent
from app.models.base import utcnow
from app.services import audit, students

router = APIRouter(tags=["study"], responses=ERROR_RESPONSES)


class LessonEntryIn(BaseModel):
    kind: LessonEntryKind
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4_000)]


class LessonEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: LessonEntryKind
    text: str
    by_parent: bool
    created_at: datetime
    resolved_at: datetime | None


class LessonStudyOut(BaseModel):
    entries: list[LessonEntryOut]
    writable: list[LessonEntryKind]
    can_resolve: bool


@dataclass(frozen=True)
class StudyAccess:
    lesson: Lesson
    readable: set[LessonEntryKind]
    writable: set[LessonEntryKind]
    tutor: bool
    parent: bool


async def access(session: SessionDep, user: CurrentUser, lesson_id: UUID) -> StudyAccess:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None:
        raise NotFoundError("lesson_not_found", "Lesson not found")
    student, facts = await students.get_student_for(session, user.id, lesson.student_id)
    tutor = lesson.tutor_id == user.id
    parent = not tutor and student.user_id != user.id
    # Another tutor of this student has no access to this lesson's content.
    guardian = facts.effective_guardian(user.id) if parent else None
    if parent and guardian is None:
        raise NotFoundError("lesson_not_found", "Lesson not found")

    readable: set[LessonEntryKind] = set()
    if not parent or (guardian is not None and GuardianPermission.HOMEWORK in guardian.permissions):
        readable.add(LessonEntryKind.TOPIC)
    if not parent or (guardian is not None and GuardianPermission.FEEDBACK in guardian.permissions):
        readable.update((LessonEntryKind.NOTE, LessonEntryKind.FEEDBACK))
    if not readable:
        raise ForbiddenError("study_access", "No access to lesson study records")
    ended = lesson.ends_at <= utcnow()
    completed = ended and lesson.status in {LessonStatus.CONFIRMED, LessonStatus.DONE}
    writable = readable & (
        {LessonEntryKind.TOPIC, LessonEntryKind.NOTE}
        if tutor
        else {LessonEntryKind.TOPIC, LessonEntryKind.FEEDBACK}
    )
    if not completed:
        writable.discard(LessonEntryKind.FEEDBACK)
    if lesson.status in {LessonStatus.CANCELLED, LessonStatus.MISSED}:
        writable.clear()
    return StudyAccess(lesson, readable, writable, tutor, parent)


@router.get("/lessons/{lesson_id}/study")
async def list_entries(lesson_id: UUID, user: CurrentUser, session: SessionDep) -> LessonStudyOut:
    facts = await access(session, user, lesson_id)
    rows = await session.scalars(
        select(LessonEntry)
        .where(LessonEntry.lesson_id == lesson_id, LessonEntry.kind.in_(facts.readable))
        .order_by(LessonEntry.created_at, LessonEntry.id)
    )
    return LessonStudyOut(
        entries=[LessonEntryOut.model_validate(row) for row in rows],
        writable=sorted(facts.writable),
        can_resolve=facts.tutor,
    )


@router.post("/lessons/{lesson_id}/study", status_code=status.HTTP_201_CREATED)
async def add_entry(
    lesson_id: UUID, body: LessonEntryIn, user: CurrentUser, session: SessionDep
) -> LessonEntryOut:
    facts = await access(session, user, lesson_id)
    if body.kind not in facts.writable:
        raise ForbiddenError("study_action", "This record cannot be added")
    row = LessonEntry(
        lesson_id=lesson_id,
        author_id=user.id,
        kind=body.kind,
        text=body.text,
        by_parent=facts.parent,
    )
    session.add(row)
    await session.flush()
    audit.record(
        session,
        actor_id=user.id,
        action="study.entry_added",
        entity_type="lesson_entry",
        entity_id=row.id,
        on_behalf_of_student_id=facts.lesson.student_id if facts.parent else None,
        data={"kind": body.kind.value},
    )
    result = LessonEntryOut.model_validate(row)
    await session.commit()
    return result


@router.post("/lessons/{lesson_id}/study/{entry_id}/resolve")
async def resolve_topic(
    lesson_id: UUID, entry_id: UUID, user: CurrentUser, session: SessionDep
) -> LessonEntryOut:
    facts = await access(session, user, lesson_id)
    if not facts.tutor:
        raise ForbiddenError("study_action", "Only the assigned tutor can close a topic")
    row = await session.scalar(
        select(LessonEntry)
        .where(LessonEntry.id == entry_id, LessonEntry.lesson_id == lesson_id)
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("study_entry_not_found", "Record not found")
    if row.kind is not LessonEntryKind.TOPIC:
        raise ConflictError("study_action", "Only a topic can be resolved")
    if row.resolved_at is None:
        row.resolved_at = utcnow()
        audit.record(
            session,
            actor_id=user.id,
            action="study.topic_resolved",
            entity_type="lesson_entry",
            entity_id=row.id,
        )
    result = LessonEntryOut.model_validate(row)
    await session.commit()
    return result


class OpenTopicOut(BaseModel):
    id: UUID
    lesson_id: UUID
    subject: str
    text: str
    created_at: datetime


@router.get("/students/{student_id}/study/open-topics")
async def open_topics(
    student_id: UUID, user: CurrentUser, session: SessionDep
) -> list[OpenTopicOut]:
    student, facts = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_HOMEWORK
    )
    query = (
        select(LessonEntry, TutorStudent.subject)
        .join(Lesson, Lesson.id == LessonEntry.lesson_id)
        .join(TutorStudent, TutorStudent.id == Lesson.tutoring_id)
        .where(
            Lesson.student_id == student_id,
            LessonEntry.kind == LessonEntryKind.TOPIC,
            LessonEntry.resolved_at.is_(None),
        )
        .order_by(LessonEntry.created_at.desc(), LessonEntry.id)
    )
    guardian = facts.effective_guardian(user.id)
    family = student.user_id == user.id or (
        guardian is not None and GuardianPermission.HOMEWORK in guardian.permissions
    )
    if not family:
        query = query.where(Lesson.tutor_id == user.id)
    return [
        OpenTopicOut(
            id=row.id,
            lesson_id=row.lesson_id,
            subject=subject,
            text=row.text,
            created_at=row.created_at,
        )
        for row, subject in await session.execute(query)
    ]
