import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.rules import LessonFormat
from app.models.base import Base
from app.models.user import StudentProfile, User

__all__ = ["LessonFormat", "TutorStudent", "str_enum"]


def str_enum(enum: type[StrEnum], name: str) -> Enum:
    """Store a StrEnum as varchar + CHECK: adding a value needs no `ALTER TYPE`."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )


class TutorStudent(Base):
    """A tutor teaches a student a subject at an agreed price, duration and format."""

    __tablename__ = "tutor_students"
    __table_args__ = (
        UniqueConstraint(
            "tutor_id", "student_id", "subject", name="uq_tutor_students_tutor_student_subject"
        ),
        CheckConstraint("price_kopecks >= 0", name="price_not_negative"),
        CheckConstraint("duration_minutes BETWEEN 15 AND 600", name="duration_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tutor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tutor_profiles.user_id", ondelete="CASCADE")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(String(100))
    price_kopecks: Mapped[int]
    duration_minutes: Mapped[int]
    lesson_format: Mapped[LessonFormat] = mapped_column(str_enum(LessonFormat, "lesson_format"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    student: Mapped[StudentProfile] = relationship(back_populates="tutorings", lazy="raise")
    # tutor_profiles.user_id is users.id, so the tutor's account is reachable directly.
    tutor: Mapped[User] = relationship(
        primaryjoin="TutorStudent.tutor_id == User.id",
        foreign_keys=[tutor_id],
        viewonly=True,
        lazy="raise",
    )
