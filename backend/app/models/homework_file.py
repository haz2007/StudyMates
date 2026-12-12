from uuid import UUID

from sqlalchemy import ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class HomeworkFile(Base):
    __tablename__ = "homework_files"

    homework_id: Mapped[UUID] = mapped_column(
        ForeignKey("homework.id", ondelete="CASCADE"), primary_key=True
    )
    side: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
