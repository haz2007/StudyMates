"""Lessons: one row each, booked by a student or parent or set by the tutor (ADR 0010).

Two lessons of one tutor, or of one student, never overlap while they are requested or
confirmed: exclusion constraints in migration 0007 refuse the second one.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.tutoring import LessonFormat, str_enum


class LessonStatus(StrEnum):
    REQUESTED = "requested"
    CONFIRMED = "confirmed"
    DONE = "done"
    CANCELLED = "cancelled"
    MISSED = "missed"


ACTIVE_STATUSES = (LessonStatus.REQUESTED, LessonStatus.CONFIRMED)
"""Lessons that hold their time: the overlap constraints cover only these."""


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        CheckConstraint("price_kopecks >= 0", name="price_not_negative"),
        Index("ix_lessons_tutor_id_starts_at", "tutor_id", "starts_at"),
        Index("ix_lessons_student_id_starts_at", "student_id", "starts_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tutoring_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tutor_students.id", ondelete="CASCADE"), index=True
    )
    # Copies of the tutoring's sides: the overlap constraints and lists need them.
    tutor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE")
    )
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    lesson_format: Mapped[LessonFormat] = mapped_column(str_enum(LessonFormat, "lesson_format"))
    status: Mapped[LessonStatus] = mapped_column(str_enum(LessonStatus, "lesson_status"))
    price_kopecks: Mapped[int]
    """The tutoring's price when the lesson was booked."""
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    cancelled_at: Mapped[datetime | None]
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    late_cancellation: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
