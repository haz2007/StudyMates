from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.models import ParentProfile, Role, StudentProfile, TutorProfile, User
from app.schemas.users import UpdateMeRequest
from app.services import audit, students
from app.services.access import role_required


def assign_role(user: User, role: Role, *, birth_date: date | None = None) -> None:
    """Give the user a role by creating its profile. Saved on the next flush."""
    if role in user.roles:
        raise ConflictError("role_exists", f"You already have the {role} role")
    match role:
        case Role.TUTOR:
            user.tutor_profile = TutorProfile(subjects=[])
        case Role.STUDENT:
            user.student_profile = StudentProfile(full_name=user.full_name, birth_date=birth_date)
        case Role.PARENT:
            user.parent_profile = ParentProfile()


async def add_role(
    session: AsyncSession, user: User, role: Role, *, birth_date: date | None = None
) -> None:
    assign_role(user, role, birth_date=birth_date)
    audit.record(
        session,
        actor_id=user.id,
        action="user.role_added",
        entity_type="user",
        entity_id=user.id,
        data={"role": role},
    )
    await session.commit()


async def update_me(session: AsyncSession, user: User, data: UpdateMeRequest) -> None:
    fields = data.model_fields_set
    if data.full_name is not None:
        user.full_name = data.full_name
        if user.student_profile is not None:
            user.student_profile.full_name = data.full_name
    if data.timezone is not None:
        user.timezone = data.timezone
    if "birth_date" in fields:
        if user.student_profile is None:
            raise role_required(Role.STUDENT)
        student = await students.load_student(session, user.student_profile.id)
        assert student is not None
        students.change_birth_date(student, data.birth_date, actor_id=user.id)
    if data.subjects is not None:
        if user.tutor_profile is None:
            raise role_required(Role.TUTOR)
        user.tutor_profile.subjects = list(dict.fromkeys(data.subjects))
    for field in ("auto_confirm", "late_cancel_hours"):
        value = getattr(data, field)
        if value is not None:
            if user.tutor_profile is None:
                raise role_required(Role.TUTOR)
            setattr(user.tutor_profile, field, value)

    audit.record(
        session,
        actor_id=user.id,
        action="user.updated",
        entity_type="user",
        entity_id=user.id,
        data={"fields": sorted(fields)},
    )
    await session.commit()
