from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import ConflictError, NotFoundError
from app.domain.permissions import Action, GuardianPermission
from app.models import (
    Lesson,
    LessonCharge,
    LessonPayment,
    LessonStatus,
    StudentProfile,
    TutorStudent,
    User,
)
from app.models.base import utcnow
from app.services import audit, students

router = APIRouter(prefix="/payments", tags=["payments"], responses=ERROR_RESPONSES)


class ChargeIn(BaseModel):
    due_on: date | None = None


class PaymentIn(BaseModel):
    id: UUID
    amount_kopecks: int = Field(gt=0, le=10_000_000, strict=True)


class ChargeOut(BaseModel):
    lesson_id: UUID
    student_id: UUID
    student_name: str
    tutor_name: str
    subject: str
    starts_at: datetime
    amount_kopecks: int
    paid_kopecks: int
    remaining_kopecks: int
    due_on: date | None
    overdue: bool
    can_record_payment: bool


@router.get("")
async def list_charges(
    user: CurrentUser, session: SessionDep, student_id: UUID | None = None
) -> list[ChargeOut]:
    paid = (
        select(LessonPayment.lesson_id, func.sum(LessonPayment.amount_kopecks).label("total"))
        .group_by(LessonPayment.lesson_id)
        .subquery()
    )
    query = (
        select(
            LessonCharge,
            Lesson,
            StudentProfile.full_name,
            User.full_name,
            User.timezone,
            TutorStudent.subject,
            func.coalesce(paid.c.total, 0),
        )
        .join(Lesson, Lesson.id == LessonCharge.lesson_id)
        .join(StudentProfile, StudentProfile.id == Lesson.student_id)
        .join(User, User.id == Lesson.tutor_id)
        .join(TutorStudent, TutorStudent.id == Lesson.tutoring_id)
        .outerjoin(paid, paid.c.lesson_id == LessonCharge.lesson_id)
        .order_by(LessonCharge.due_on.asc().nulls_last(), Lesson.starts_at.desc(), Lesson.id)
    )
    if student_id is None:
        query = query.where(or_(Lesson.tutor_id == user.id, StudentProfile.user_id == user.id))
    else:
        student, facts = await students.get_student_for(
            session, user.id, student_id, Action.STUDENT_FINANCE
        )
        query = query.where(Lesson.student_id == student_id)
        guardian = facts.effective_guardian(user.id)
        family_access = student.user_id == user.id or (
            guardian is not None and GuardianPermission.FINANCE in guardian.permissions
        )
        if not family_access:
            query = query.where(Lesson.tutor_id == user.id)

    now = utcnow()
    rows = await session.execute(query)
    return [
        ChargeOut(
            lesson_id=lesson.id,
            student_id=lesson.student_id,
            student_name=student_name,
            tutor_name=tutor_name,
            subject=subject,
            starts_at=lesson.starts_at,
            amount_kopecks=charge.amount_kopecks,
            paid_kopecks=total,
            remaining_kopecks=charge.amount_kopecks - total,
            due_on=charge.due_on,
            overdue=(
                total < charge.amount_kopecks
                and charge.due_on is not None
                and charge.due_on < now.astimezone(ZoneInfo(timezone)).date()
            ),
            can_record_payment=lesson.tutor_id == user.id,
        )
        for charge, lesson, student_name, tutor_name, timezone, subject, total in rows
    ]


@router.put("/charges/{lesson_id}", status_code=204)
async def add_charge(
    lesson_id: UUID, body: ChargeIn, user: CurrentUser, session: SessionDep
) -> None:
    lesson = await session.scalar(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.tutor_id == user.id).with_for_update()
    )
    if lesson is None:
        raise NotFoundError("lesson_not_found", "Lesson not found")
    if await session.get(LessonCharge, lesson_id) is not None:
        return
    completed = lesson.ends_at <= utcnow() and lesson.status in {
        LessonStatus.CONFIRMED,
        LessonStatus.DONE,
    }
    late_cancellation = lesson.status is LessonStatus.CANCELLED and lesson.late_cancellation
    if lesson.price_kopecks <= 0 or not (completed or late_cancellation):
        raise ConflictError("charge_ineligible", "This lesson cannot be charged")
    session.add(
        LessonCharge(
            lesson_id=lesson_id,
            amount_kopecks=lesson.price_kopecks,
            due_on=body.due_on,
        )
    )
    audit.record(
        session,
        actor_id=user.id,
        action="payments.charged",
        entity_type="lesson",
        entity_id=lesson_id,
        data={"amount_kopecks": lesson.price_kopecks},
    )
    await session.commit()


@router.post("/charges/{lesson_id}/payments", status_code=204)
async def record_payment(
    lesson_id: UUID, body: PaymentIn, user: CurrentUser, session: SessionDep
) -> None:
    charge = await session.scalar(
        select(LessonCharge)
        .join(Lesson, Lesson.id == LessonCharge.lesson_id)
        .where(LessonCharge.lesson_id == lesson_id, Lesson.tutor_id == user.id)
        .with_for_update(of=LessonCharge)
    )
    if charge is None:
        raise NotFoundError("charge_not_found", "Charge not found")
    existing = await session.get(LessonPayment, body.id)
    if existing is not None and (existing.lesson_id, existing.amount_kopecks) == (
        lesson_id,
        body.amount_kopecks,
    ):
        return
    paid = await session.scalar(
        select(func.coalesce(func.sum(LessonPayment.amount_kopecks), 0)).where(
            LessonPayment.lesson_id == lesson_id
        )
    )
    if body.amount_kopecks > charge.amount_kopecks - (paid or 0):
        raise ConflictError("payment_exceeds_balance", "Payment exceeds the remaining amount")
    statement = (
        insert(LessonPayment)
        .values(
            id=body.id,
            lesson_id=lesson_id,
            amount_kopecks=body.amount_kopecks,
        )
        .on_conflict_do_nothing(index_elements=[LessonPayment.id])
        .returning(LessonPayment.id)
    )
    if await session.scalar(statement) is None:
        raise ConflictError("payment_id_used", "Payment ID has already been used")
    audit.record(
        session,
        actor_id=user.id,
        action="payments.recorded",
        entity_type="lesson_payment",
        entity_id=body.id,
        data={"lesson_id": str(lesson_id), "amount_kopecks": body.amount_kopecks},
    )
    await session.commit()
