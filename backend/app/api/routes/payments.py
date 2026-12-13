from base64 import b64decode
from binascii import Error as Base64Error
from datetime import date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Response
from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import CurrentUser, MailerDep, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.domain.permissions import Action, GuardianPermission
from app.models import (
    Lesson,
    LessonCharge,
    LessonPayment,
    LessonStatus,
    PaymentReport,
    StudentProfile,
    TutorProfile,
    TutorStudent,
    User,
)
from app.models.base import utcnow
from app.services import audit, notifications, students

router = APIRouter(prefix="/payments", tags=["payments"], responses=ERROR_RESPONSES)
MAX_SCREENSHOT_BYTES = 5 * 1024 * 1024
MAX_SCREENSHOT_BASE64 = ((MAX_SCREENSHOT_BYTES + 2) // 3) * 4


class ChargeIn(BaseModel):
    due_on: date | None = None


class PaymentIn(BaseModel):
    id: UUID
    amount_kopecks: int = Field(gt=0, le=10_000_000, strict=True)


class TransferSettings(BaseModel):
    url: AnyHttpUrl | None = Field(max_length=2048)
    phone: str | None = Field(default=None, pattern=r"^\+7[0-9]{10}$")
    bank: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
        | None
    ) = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and (value.scheme != "https" or value.username or value.password):
            raise ValueError("Use an HTTPS transfer link from your bank")
        return value


class ReportIn(BaseModel):
    amount_kopecks: int = Field(gt=0, le=10_000_000, strict=True)

    screenshot: str | None = Field(default=None, max_length=MAX_SCREENSHOT_BASE64)


def _decode_screenshot(encoded: str | None) -> tuple[bytes | None, str | None]:
    if encoded is None:
        return None, None
    try:
        content = b64decode(encoded, validate=True)
    except (ValueError, Base64Error):
        raise AppError(
            "payment_screenshot_invalid", "Invalid screenshot", status_code=422
        ) from None
    if len(content) > MAX_SCREENSHOT_BYTES:
        raise AppError("payment_screenshot_too_large", "Screenshot exceeds 5 MiB", status_code=413)
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return content, "png"
    if content.startswith(b"\xff\xd8\xff"):
        return content, "jpeg"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return content, "webp"
    raise AppError("payment_screenshot_invalid", "Use PNG, JPEG or WebP", status_code=422)


class ReportDecision(BaseModel):
    approved: bool


class ReportOut(BaseModel):
    id: UUID
    amount_kopecks: int
    has_screenshot: bool


@router.get("/transfer-settings")
async def transfer_settings(user: CurrentUser) -> TransferSettings:
    if user.tutor_profile is None:
        raise ForbiddenError()
    return TransferSettings.model_validate(
        {
            "url": user.tutor_profile.payment_url,
            "phone": user.tutor_profile.payment_phone,
            "bank": user.tutor_profile.payment_bank,
        }
    )


@router.put("/transfer-settings")
async def set_transfer_settings(
    body: TransferSettings, user: CurrentUser, session: SessionDep
) -> TransferSettings:
    if user.tutor_profile is None:
        raise ForbiddenError()
    user.tutor_profile.payment_url = str(body.url) if body.url else None
    if "phone" in body.model_fields_set:
        user.tutor_profile.payment_phone = body.phone
    if "bank" in body.model_fields_set:
        user.tutor_profile.payment_bank = body.bank
    await session.commit()
    return await transfer_settings(user)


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
    payment_url: str | None
    payment_phone: str | None
    payment_bank: str | None
    pending_report: ReportOut | None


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
            TutorProfile.payment_url,
            TutorProfile.payment_phone,
            TutorProfile.payment_bank,
            PaymentReport,
            func.coalesce(paid.c.total, 0),
        )
        .join(Lesson, Lesson.id == LessonCharge.lesson_id)
        .join(StudentProfile, StudentProfile.id == Lesson.student_id)
        .join(User, User.id == Lesson.tutor_id)
        .join(TutorStudent, TutorStudent.id == Lesson.tutoring_id)
        .join(TutorProfile, TutorProfile.user_id == Lesson.tutor_id)
        .outerjoin(
            PaymentReport, (PaymentReport.lesson_id == Lesson.id) & PaymentReport.approved.is_(None)
        )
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
            payment_url=payment_url if total < charge.amount_kopecks else None,
            payment_phone=payment_phone if total < charge.amount_kopecks else None,
            payment_bank=payment_bank if total < charge.amount_kopecks else None,
            pending_report=ReportOut(
                id=report.id,
                amount_kopecks=report.amount_kopecks,
                has_screenshot=report.screenshot_type is not None,
            )
            if report
            else None,
        )
        for (
            charge,
            lesson,
            student_name,
            tutor_name,
            timezone,
            subject,
            payment_url,
            payment_phone,
            payment_bank,
            report,
            total,
        ) in rows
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
    charge = await _lock_charge(session, lesson_id, tutor_id=user.id)
    previous = await session.get(LessonPayment, body.id)
    if previous is not None and (previous.lesson_id, previous.amount_kopecks) == (
        lesson_id,
        body.amount_kopecks,
    ):
        return
    if await _pending_report(session, lesson_id) is not None:
        raise ConflictError("payment_report_pending", "Review the reported transfer first")
    await _record_payment(session, user, charge, body)
    await session.commit()


async def _lock_charge(
    session: SessionDep, lesson_id: UUID, *, tutor_id: UUID | None = None
) -> LessonCharge:
    query = select(LessonCharge).where(LessonCharge.lesson_id == lesson_id)
    if tutor_id is not None:
        query = query.join(Lesson, Lesson.id == LessonCharge.lesson_id).where(
            Lesson.tutor_id == tutor_id
        )
    charge = await session.scalar(query.with_for_update(of=LessonCharge))
    if charge is None:
        raise NotFoundError("charge_not_found", "Charge not found")
    return charge


async def _pending_report(session: SessionDep, lesson_id: UUID) -> PaymentReport | None:
    return await session.scalar(
        select(PaymentReport).where(
            PaymentReport.lesson_id == lesson_id, PaymentReport.approved.is_(None)
        )
    )


async def _check_remaining(session: SessionDep, charge: LessonCharge, amount: int) -> None:
    paid = await session.scalar(
        select(func.coalesce(func.sum(LessonPayment.amount_kopecks), 0)).where(
            LessonPayment.lesson_id == charge.lesson_id
        )
    )
    if amount > charge.amount_kopecks - (paid or 0):
        raise ConflictError("payment_exceeds_balance", "Payment exceeds the remaining amount")


async def _record_payment(
    session: SessionDep, user: CurrentUser, charge: LessonCharge, body: PaymentIn
) -> None:
    await _check_remaining(session, charge, body.amount_kopecks)
    lesson_id = charge.lesson_id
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


@router.post("/charges/{lesson_id}/reports", status_code=204)
async def report_transfer(
    lesson_id: UUID,
    body: ReportIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> None:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None or lesson.tutor_id == user.id:
        raise NotFoundError("charge_not_found", "Charge not found")
    guardian_report = await _require_family_finance(session, user, lesson.student_id)
    screenshot, screenshot_type = _decode_screenshot(body.screenshot)
    charge = await _lock_charge(session, lesson_id)
    if await _pending_report(session, lesson_id) is not None:
        raise ConflictError("payment_report_pending", "A transfer is already awaiting review")
    await _check_remaining(session, charge, body.amount_kopecks)
    report = PaymentReport(
        lesson_id=lesson_id,
        amount_kopecks=body.amount_kopecks,
        screenshot=screenshot,
        screenshot_type=screenshot_type,
    )
    session.add(report)
    await session.flush()
    audit.record(
        session,
        actor_id=user.id,
        action="payments.reported",
        entity_type="payment_report",
        entity_id=report.id,
        on_behalf_of_student_id=lesson.student_id if guardian_report else None,
        data={"lesson_id": str(lesson_id), "amount_kopecks": body.amount_kopecks},
    )
    await session.commit()
    background.add_task(
        notifications.notify_participants,
        mailer,
        lesson.student_id,
        lesson.tutor_id,
        user.id,
        GuardianPermission.FINANCE,
    )


@router.put("/charges/{lesson_id}/reports/{report_id}", status_code=204)
async def review_transfer(
    lesson_id: UUID,
    report_id: UUID,
    body: ReportDecision,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> None:
    charge = await _lock_charge(session, lesson_id, tutor_id=user.id)
    report = await session.get(PaymentReport, report_id)
    if report is None or report.lesson_id != lesson_id:
        raise NotFoundError("payment_report_not_found", "Transfer report not found")
    if report.approved is body.approved:
        return
    if report.approved is not None:
        raise ConflictError("payment_report_reviewed", "The transfer has already been reviewed")
    if body.approved:
        await _record_payment(
            session, user, charge, PaymentIn(id=report.id, amount_kopecks=report.amount_kopecks)
        )
    report.approved = body.approved
    audit.record(
        session,
        actor_id=user.id,
        action="payments.report_reviewed",
        entity_type="payment_report",
        entity_id=report.id,
        data={"approved": body.approved},
    )
    lesson = await session.get(Lesson, lesson_id)
    assert lesson is not None
    await session.commit()
    background.add_task(
        notifications.notify_participants,
        mailer,
        lesson.student_id,
        lesson.tutor_id,
        user.id,
        GuardianPermission.FINANCE,
    )


async def _require_family_finance(session: SessionDep, user: CurrentUser, student_id: UUID) -> bool:
    student, facts = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_FINANCE
    )
    guardian = facts.effective_guardian(user.id)
    if student.user_id != user.id and (
        guardian is None or GuardianPermission.FINANCE not in guardian.permissions
    ):
        raise ForbiddenError()
    return student.user_id != user.id


@router.get("/charges/{lesson_id}/reports/{report_id}/screenshot", response_class=Response)
async def download_report_screenshot(
    lesson_id: UUID, report_id: UUID, user: CurrentUser, session: SessionDep
) -> Response:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None:
        raise NotFoundError("charge_not_found", "Charge not found")
    if lesson.tutor_id != user.id:
        await _require_family_finance(session, user, lesson.student_id)
    row = (
        await session.execute(
            select(PaymentReport.screenshot, PaymentReport.screenshot_type).where(
                PaymentReport.id == report_id, PaymentReport.lesson_id == lesson_id
            )
        )
    ).one_or_none()
    if row is None or row.screenshot is None or row.screenshot_type is None:
        raise NotFoundError("payment_screenshot_not_found", "Screenshot not found")
    extension = row.screenshot_type
    return Response(
        content=row.screenshot,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="receipt.{extension}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
