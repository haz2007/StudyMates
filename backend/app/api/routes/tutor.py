from uuid import UUID

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.schemas.students import TutorStudentItem, UpdateTutoringRequest, tutor_student_item
from app.services import tutoring

router = APIRouter(prefix="/tutor", tags=["tutor"], responses=ERROR_RESPONSES)


@router.get("/students")
async def list_students(user: CurrentUser, session: SessionDep) -> list[TutorStudentItem]:
    """The tutor's students with the agreed subject, price, duration and format."""
    return [tutor_student_item(item) for item in await tutoring.list_tutor_students(session, user)]


@router.patch("/students/{tutoring_id}")
async def update_student_terms(
    tutoring_id: UUID, body: UpdateTutoringRequest, user: CurrentUser, session: SessionDep
) -> TutorStudentItem:
    item = await tutoring.update_tutoring(session, user, tutoring_id, body)
    return tutor_student_item(item)
