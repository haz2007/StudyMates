from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Homework(Base):
    __tablename__ = "homework"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tutoring_id: Mapped[UUID] = mapped_column(
        ForeignKey("tutor_students.id", ondelete="CASCADE"), index=True
    )
    lesson_id: Mapped[UUID | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    instructions: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    submission: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None]
    submitted_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    submitted_by_parent: Mapped[bool | None]
    review: Mapped[str | None] = mapped_column(Text)
    accepted: Mapped[bool | None]
