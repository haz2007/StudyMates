from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class LessonCharge(Base):
    __tablename__ = "lesson_charges"
    __table_args__ = (CheckConstraint("amount_kopecks > 0", name="positive_amount"),)

    lesson_id: Mapped[UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True
    )
    amount_kopecks: Mapped[int]
    due_on: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LessonPayment(Base):
    __tablename__ = "lesson_payments"
    __table_args__ = (CheckConstraint("amount_kopecks > 0", name="positive_amount"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[UUID] = mapped_column(
        ForeignKey("lesson_charges.lesson_id", ondelete="CASCADE"), index=True
    )
    amount_kopecks: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PaymentReport(Base):
    __tablename__ = "payment_reports"
    __table_args__ = (
        CheckConstraint("amount_kopecks > 0", name="positive_amount"),
        Index(
            "ix_payment_reports_pending",
            "lesson_id",
            unique=True,
            postgresql_where=text("approved IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    lesson_id: Mapped[UUID] = mapped_column(
        ForeignKey("lesson_charges.lesson_id", ondelete="CASCADE")
    )
    amount_kopecks: Mapped[int]
    approved: Mapped[bool | None]
    screenshot: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    screenshot_type: Mapped[str | None] = mapped_column(String(16))
