import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.permissions import GuardianAccess, GuardianPermission
from app.models.base import Base
from app.models.user import StudentProfile, User


class GuardianLink(Base):
    """A parent (guardian) of a student, with granular permissions.

    `consented_at` is when the student agreed to share data; it matters only while the
    student is an adult with an account (see app.domain.permissions).
    """

    __tablename__ = "guardian_links"
    __table_args__ = (
        UniqueConstraint("guardian_id", "student_id", name="uq_guardian_links_guardian_student"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    guardian_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"), index=True
    )
    can_schedule: Mapped[bool] = mapped_column(default=True)
    can_homework: Mapped[bool] = mapped_column(default=True)
    can_finance: Mapped[bool] = mapped_column(default=True)
    can_feedback: Mapped[bool] = mapped_column(default=True)
    consented_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    guardian: Mapped[User] = relationship(lazy="raise")
    student: Mapped[StudentProfile] = relationship(back_populates="guardian_links", lazy="raise")

    @property
    def active(self) -> bool:
        return self.revoked_at is None

    @property
    def permissions(self) -> frozenset[GuardianPermission]:
        flags = {
            GuardianPermission.SCHEDULE: self.can_schedule,
            GuardianPermission.HOMEWORK: self.can_homework,
            GuardianPermission.FINANCE: self.can_finance,
            GuardianPermission.FEEDBACK: self.can_feedback,
        }
        return frozenset(permission for permission, allowed in flags.items() if allowed)

    def set_permissions(self, permissions: frozenset[GuardianPermission]) -> None:
        self.can_schedule = GuardianPermission.SCHEDULE in permissions
        self.can_homework = GuardianPermission.HOMEWORK in permissions
        self.can_finance = GuardianPermission.FINANCE in permissions
        self.can_feedback = GuardianPermission.FEEDBACK in permissions

    def to_access(self) -> GuardianAccess:
        return GuardianAccess(
            guardian_id=self.guardian_id,
            permissions=self.permissions,
            consented=self.consented_at is not None,
            active=self.active,
        )
