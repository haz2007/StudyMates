from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.schemas.students import (
    ChildItem,
    CreateChildRequest,
    GuardianPermissions,
    StudentDetail,
    UpdateStudentRequest,
    consent_status,
    student_detail,
)
from app.services import students

router = APIRouter(tags=["students"], responses=ERROR_RESPONSES)


async def _detail(session: SessionDep, user: CurrentUser, student_id: UUID) -> StudentDetail:
    student, facts = await students.get_student_for(session, user.id, student_id)
    return student_detail(student, facts, user.id)


@router.get("/students/{student_id}")
async def get_student(student_id: UUID, user: CurrentUser, session: SessionDep) -> StudentDetail:
    """A student with their tutors and guardians, as far as the current user may see."""
    return await _detail(session, user, student_id)


@router.patch("/students/{student_id}")
async def update_student(
    student_id: UUID, body: UpdateStudentRequest, user: CurrentUser, session: SessionDep
) -> StudentDetail:
    await students.update_student(session, user, student_id, body)
    return await _detail(session, user, student_id)


@router.get("/children")
async def list_children(user: CurrentUser, session: SessionDep) -> list[ChildItem]:
    """Students the current user is a guardian of, including requests awaiting consent."""
    items = []
    for link, student, facts in await students.list_children(session, user):
        has_access = facts.guardian_link_grants_access(link.to_access())
        items.append(
            ChildItem(
                link_id=link.id,
                student_id=student.id,
                full_name=student.full_name,
                consent_status=consent_status(link, facts),
                permissions=GuardianPermissions.from_set(link.permissions),
                student=student_detail(student, facts, user.id) if has_access else None,
            )
        )
    return items


@router.post("/children", status_code=status.HTTP_201_CREATED)
async def create_child(
    body: CreateChildRequest, user: CurrentUser, session: SessionDep
) -> StudentDetail:
    """Add a child who has no account; the parent manages their profile."""
    student_id = await students.create_child(session, user, body)
    return await _detail(session, user, student_id)
