"""ORM models. Importing this package registers every table on `Base.metadata`."""

from app.models.audit import AuditLog
from app.models.auth import PasswordResetToken, RefreshSession
from app.models.base import Base
from app.models.guardian import GuardianLink
from app.models.homework import Homework
from app.models.homework_file import HomeworkFile
from app.models.invitation import Invitation, InvitationKind, InvitationStatus
from app.models.lesson import Lesson, LessonSeries, LessonStatus
from app.models.payment import LessonCharge, LessonPayment, PaymentReport
from app.models.rules import SchedulingRule
from app.models.schedule import (
    BusyBlock,
    Place,
    ScheduleBreak,
    ScheduleSource,
    SourceKind,
    TemplateEntry,
)
from app.models.study import LessonEntry, LessonEntryKind
from app.models.tutoring import LessonFormat, TutorStudent
from app.models.user import ParentProfile, Role, StudentProfile, TutorProfile, User

__all__ = [
    "AuditLog",
    "Base",
    "BusyBlock",
    "GuardianLink",
    "Homework",
    "HomeworkFile",
    "Invitation",
    "InvitationKind",
    "InvitationStatus",
    "Lesson",
    "LessonCharge",
    "LessonEntry",
    "LessonEntryKind",
    "LessonFormat",
    "LessonPayment",
    "LessonSeries",
    "LessonStatus",
    "ParentProfile",
    "PasswordResetToken",
    "PaymentReport",
    "Place",
    "RefreshSession",
    "Role",
    "ScheduleBreak",
    "ScheduleSource",
    "SchedulingRule",
    "SourceKind",
    "StudentProfile",
    "TemplateEntry",
    "TutorProfile",
    "TutorStudent",
    "User",
]
