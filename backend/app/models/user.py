import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, false, func
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.guardian import GuardianLink
    from app.models.tutoring import TutorStudent

DEFAULT_TIMEZONE = "Europe/Moscow"


class Role(StrEnum):
    TUTOR = "tutor"
    STUDENT = "student"
    PARENT = "parent"


class User(Base):
    """An account. Its roles are the profiles it has: one user can be a tutor and a parent."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "notification_channel IN ('off', 'email', 'telegram')",
            name="notification_channel",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64), default=DEFAULT_TIMEZONE)
    notification_channel: Mapped[str] = mapped_column(String(8), server_default="off")
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_link_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    telegram_link_expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    tutor_profile: Mapped["TutorProfile | None"] = relationship(
        back_populates="user", lazy="selectin"
    )
    student_profile: Mapped["StudentProfile | None"] = relationship(
        back_populates="user", lazy="selectin"
    )
    parent_profile: Mapped["ParentProfile | None"] = relationship(
        back_populates="user", lazy="selectin"
    )

    @property
    def roles(self) -> list[Role]:
        profiles = {
            Role.TUTOR: self.tutor_profile,
            Role.STUDENT: self.student_profile,
            Role.PARENT: self.parent_profile,
        }
        return [role for role, profile in profiles.items() if profile is not None]


class TutorProfile(Base):
    __tablename__ = "tutor_profiles"
    __table_args__ = (
        CheckConstraint("late_cancel_hours BETWEEN 0 AND 168", name="late_cancel_hours_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    subjects: Mapped[list[str]] = mapped_column(ARRAY(String(100)), server_default="{}")
    payment_phone: Mapped[str | None] = mapped_column(String(12))
    payment_bank: Mapped[str | None] = mapped_column(String(100))
    payment_url: Mapped[str | None] = mapped_column(String(2048))
    auto_confirm: Mapped[bool] = mapped_column(default=False, server_default=false())
    """Bookings by students and parents are confirmed without the tutor."""
    late_cancel_hours: Mapped[int] = mapped_column(default=24, server_default="24")
    """A student's cancellation closer than this to the lesson is a late one."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship(back_populates="tutor_profile", lazy="raise")


class StudentProfile(Base):
    """A student. `user_id` is empty for a child without an account, managed by a parent."""

    __tablename__ = "student_profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    full_name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User | None] = relationship(back_populates="student_profile", lazy="raise")
    tutorings: Mapped[list["TutorStudent"]] = relationship(back_populates="student", lazy="raise")
    guardian_links: Mapped[list["GuardianLink"]] = relationship(
        back_populates="student", lazy="raise"
    )


class ParentProfile(Base):
    __tablename__ = "parent_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship(back_populates="parent_profile", lazy="raise")
