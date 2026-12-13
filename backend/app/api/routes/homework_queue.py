from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.models import Homework, StudentProfile, TutorStudent

router = APIRouter(tags=["homework"], responses=ERROR_RESPONSES)


class ReviewQueueItem(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    subject: str
    instructions: str
    submitted_at: datetime


@router.get("/homework/review-queue")
async def review_queue(user: CurrentUser, session: SessionDep) -> list[ReviewQueueItem]:
    """Submissions awaiting review by the tutor who assigned them."""
    rows = await session.execute(
        select(
            Homework.id,
            StudentProfile.id,
            StudentProfile.full_name,
            TutorStudent.subject,
            Homework.instructions,
            Homework.submitted_at,
        )
        .join(TutorStudent, TutorStudent.id == Homework.tutoring_id)
        .join(StudentProfile, StudentProfile.id == TutorStudent.student_id)
        .where(
            TutorStudent.tutor_id == user.id,
            Homework.submitted_at.is_not(None),
            Homework.submission.is_not(None),
            Homework.accepted.is_(None),
        )
        .order_by(Homework.submitted_at, Homework.id)
    )
    return [
        ReviewQueueItem(
            id=homework_id,
            student_id=student_id,
            student_name=name,
            subject=subject,
            instructions=instructions,
            submitted_at=submitted,
        )
        for homework_id, student_id, name, subject, instructions, submitted in rows
        if submitted is not None
    ]
