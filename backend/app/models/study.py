from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.tutoring import str_enum


class LessonEntryKind(StrEnum):
    TOPIC = "topic"
    NOTE = "note"
    FEEDBACK = "feedback"


class LessonEntry(Base):
    __tablename__ = "lesson_entries"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    lesson_id: Mapped[UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[LessonEntryKind] = mapped_column(str_enum(LessonEntryKind, "lesson_entry_kind"))
    text: Mapped[str] = mapped_column(Text)
    by_parent: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    resolved_at: Mapped[datetime | None]
