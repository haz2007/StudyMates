from datetime import date
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.models import Role, User
from app.models.user import DEFAULT_TIMEZONE
from app.schemas.common import BirthDate, FullName, Password, Subject, TimeZoneName, Token
from app.schemas.rules import DayWindowIn


class TutorProfileOut(BaseModel):
    subjects: list[str]
    auto_confirm: bool = Field(description="Bookings by students and parents need no confirmation")
    late_cancel_hours: int = Field(
        description="A student's cancellation closer than this to the lesson is late"
    )


class StudentProfileOut(BaseModel):
    id: UUID
    birth_date: date | None


class MeResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    timezone: str
    roles: list[Role]
    tutor: TutorProfileOut | None
    student: StudentProfileOut | None

    @classmethod
    def from_user(cls, user: User) -> Self:
        tutor = user.tutor_profile
        student = user.student_profile
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            timezone=user.timezone,
            roles=user.roles,
            tutor=TutorProfileOut(
                subjects=list(tutor.subjects),
                auto_confirm=tutor.auto_confirm,
                late_cancel_hours=tutor.late_cancel_hours,
            )
            if tutor
            else None,
            student=StudentProfileOut(id=student.id, birth_date=student.birth_date)
            if student
            else None,
        )


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Password
    full_name: FullName
    role: Role
    timezone: TimeZoneName = DEFAULT_TIMEZONE
    birth_date: BirthDate | None = Field(default=None, description="Students only")
    working_hours: list[DayWindowIn] | None = Field(default=None, min_length=1, max_length=7)


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(max_length=128)]


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: Token
    password: Password


class UpdateMeRequest(BaseModel):
    """Only the fields present in the request are changed."""

    full_name: FullName | None = None
    timezone: TimeZoneName | None = None
    birth_date: BirthDate | None = Field(default=None, description="Students only")
    subjects: list[Subject] | None = Field(default=None, max_length=20, description="Tutors only")
    auto_confirm: bool | None = Field(default=None, description="Tutors only")
    late_cancel_hours: int | None = Field(default=None, ge=0, le=168, description="Tutors only")


class AddRoleRequest(BaseModel):
    role: Role
    birth_date: BirthDate | None = Field(default=None, description="Students only")
