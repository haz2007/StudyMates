from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, status
from pydantic import AwareDatetime, BaseModel, StringConstraints
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, MailerDep, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.domain.permissions import Action, GuardianPermission
from app.models import Homework, HomeworkFile, Lesson, TutorStudent
from app.models.base import utcnow
from app.services import audit, notifications, students

router = APIRouter(
    prefix="/students/{student_id}/homework", tags=["homework"], responses=ERROR_RESPONSES
)
HomeworkText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)
]


class AssignmentIn(BaseModel):
    tutoring_id: UUID
    instructions: HomeworkText
    lesson_id: UUID | None = None
    due_at: AwareDatetime | None = None


class SubmissionIn(BaseModel):
    text: HomeworkText


class ReviewIn(BaseModel):
    text: HomeworkText
    accepted: bool


class HomeworkOut(BaseModel):
    id: UUID
    subject: str
    lesson_id: UUID | None
    instructions: str
    due_at: datetime | None
    created_at: datetime
    submission: str | None
    submitted_at: datetime | None
    submitted_by_parent: bool | None
    review: str | None
    accepted: bool | None
    can_submit: bool
    can_review: bool

    @classmethod
    def of(
        cls, row: Homework, tutoring: TutorStudent, *, tutor: bool, learner: bool = False
    ) -> "HomeworkOut":
        return cls(
            id=row.id,
            subject=tutoring.subject,
            lesson_id=row.lesson_id,
            instructions=row.instructions,
            due_at=row.due_at,
            created_at=row.created_at,
            submission=row.submission,
            submitted_at=row.submitted_at,
            submitted_by_parent=row.submitted_by_parent,
            review=row.review,
            accepted=row.accepted,
            can_submit=learner and not tutor and (row.submission is None or row.accepted is False),
            can_review=tutor and row.submission is not None and row.accepted is None,
        )


@router.get("")
async def list_homework(
    student_id: UUID, user: CurrentUser, session: SessionDep
) -> list[HomeworkOut]:
    student, facts = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_HOMEWORK
    )
    query = (
        select(Homework, TutorStudent)
        .join(TutorStudent, Homework.tutoring_id == TutorStudent.id)
        .where(TutorStudent.student_id == student_id)
        .order_by(Homework.created_at.desc(), Homework.id)
    )
    guardian = facts.effective_guardian(user.id)
    learner = student.user_id == user.id or (
        guardian is not None and GuardianPermission.HOMEWORK in guardian.permissions
    )
    if not learner:
        query = query.where(TutorStudent.tutor_id == user.id)
    return [
        HomeworkOut.of(row, tutoring, tutor=tutoring.tutor_id == user.id, learner=learner)
        for row, tutoring in await session.execute(query)
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def assign_homework(
    student_id: UUID,
    body: AssignmentIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> HomeworkOut:
    student, _ = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_HOMEWORK
    )
    tutoring = next(
        (
            item
            for item in student.tutorings
            if item.id == body.tutoring_id and item.tutor_id == user.id
        ),
        None,
    )
    if tutoring is None:
        raise ForbiddenError("homework_role", "Only the assigned tutor can create homework")
    if body.due_at is not None and body.due_at <= utcnow():
        raise ConflictError("homework_due_at", "Homework deadline must be in the future")
    if body.lesson_id is not None:
        lesson = await session.get(Lesson, body.lesson_id)
        if lesson is None or lesson.tutoring_id != tutoring.id:
            raise NotFoundError("lesson_not_found", "Lesson not found")
    row = Homework(
        tutoring_id=tutoring.id,
        instructions=body.instructions,
        due_at=body.due_at,
        lesson_id=body.lesson_id,
    )
    session.add(row)
    await session.flush()
    audit.record(
        session,
        actor_id=user.id,
        action="homework.assigned",
        entity_type="homework",
        entity_id=row.id,
    )
    result = HomeworkOut.of(row, tutoring, tutor=True)
    await session.commit()
    background.add_task(
        notifications.notify_participants,
        mailer,
        student_id,
        tutoring.tutor_id,
        user.id,
        GuardianPermission.HOMEWORK,
    )
    return result


@router.post("/{homework_id}/submit")
async def submit_homework(
    student_id: UUID,
    homework_id: UUID,
    body: SubmissionIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> HomeworkOut:
    student, facts = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_HOMEWORK
    )
    guardian = facts.effective_guardian(user.id)
    if student.user_id != user.id and (
        guardian is None or GuardianPermission.HOMEWORK not in guardian.permissions
    ):
        raise ForbiddenError("homework_role", "Only the student or a guardian can submit")
    row, tutoring = await find_homework(session, student_id, homework_id)
    if tutoring.tutor_id == user.id:
        raise ForbiddenError("homework_role", "The assigning tutor cannot submit this homework")
    if row.submission is not None and row.accepted is not False:
        raise ConflictError("homework_state", "This homework is already submitted")
    row.submission = body.text
    await session.execute(
        delete(HomeworkFile).where(
            HomeworkFile.homework_id == row.id, HomeworkFile.side == "submission"
        )
    )
    row.submitted_at = utcnow()
    row.submitted_by_id = user.id
    row.submitted_by_parent = student.user_id != user.id
    row.accepted = None
    row.review = None
    audit.record(
        session,
        actor_id=user.id,
        action="homework.submitted",
        entity_type="homework",
        entity_id=row.id,
        on_behalf_of_student_id=student.id if row.submitted_by_parent else None,
    )
    result = HomeworkOut.of(row, tutoring, tutor=False, learner=True)
    await session.commit()
    background.add_task(
        notifications.notify_participants,
        mailer,
        student_id,
        tutoring.tutor_id,
        user.id,
        GuardianPermission.HOMEWORK,
    )
    return result


@router.post("/{homework_id}/review")
async def review_homework(
    student_id: UUID,
    homework_id: UUID,
    body: ReviewIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> HomeworkOut:
    student, _ = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_HOMEWORK
    )
    tutoring_ids = {item.id for item in student.tutorings if item.tutor_id == user.id}
    if not tutoring_ids:
        raise ForbiddenError("homework_role", "Only the assigned tutor can review homework")
    row, tutoring = await find_homework(session, student_id, homework_id, tutoring_ids=tutoring_ids)
    if row.submission is None or row.accepted is not None:
        raise ConflictError("homework_state", "This homework is not awaiting review")
    row.review = body.text
    row.accepted = body.accepted
    audit.record(
        session,
        actor_id=user.id,
        action="homework.reviewed",
        entity_type="homework",
        entity_id=row.id,
        data={"accepted": body.accepted},
    )
    result = HomeworkOut.of(row, tutoring, tutor=True)
    await session.commit()
    background.add_task(
        notifications.notify_participants,
        mailer,
        student_id,
        tutoring.tutor_id,
        user.id,
        GuardianPermission.HOMEWORK,
    )
    return result


async def find_homework(
    session: SessionDep,
    student_id: UUID,
    homework_id: UUID,
    *,
    tutoring_ids: set[UUID] | None = None,
    lock: bool = True,
) -> tuple[Homework, TutorStudent]:
    query = (
        select(Homework, TutorStudent)
        .join(TutorStudent, Homework.tutoring_id == TutorStudent.id)
        .where(TutorStudent.student_id == student_id, Homework.id == homework_id)
    )
    if tutoring_ids is not None:
        query = query.where(Homework.tutoring_id.in_(tutoring_ids))
    if lock:
        query = query.with_for_update(of=Homework)
    result = (await session.execute(query)).one_or_none()
    if result is None:
        raise NotFoundError("homework_not_found", "Homework not found")
    return result[0], result[1]
