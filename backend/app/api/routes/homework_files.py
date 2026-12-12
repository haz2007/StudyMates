from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

import jwt
from fastapi import APIRouter, Query, Request, Response, status
from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.api.routes.homework import find_homework
from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import JWT_ALGORITHM
from app.domain.permissions import Action, GuardianPermission
from app.models import Homework, HomeworkFile
from app.models.base import utcnow
from app.services import audit, students

router = APIRouter(
    prefix="/students/{student_id}/homework/{homework_id}/files",
    tags=["homework"],
    responses=ERROR_RESPONSES,
)
Side = Literal["assignment", "submission"]
MAX_BYTES = 5 * 1024 * 1024
TOKEN_TYPE = "homework_upload"


class FileIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]

    @field_validator("name")
    @classmethod
    def safe_name(cls, name: str) -> str:
        if (
            name in {".", ".."}
            or any(char in name for char in ("/", "\\"))
            or not name.isprintable()
        ):
            raise ValueError("Invalid file name")
        return name


class FileLink(BaseModel):
    name: str
    url: str


class HomeworkFilesOut(BaseModel):
    assignment: FileLink | None
    submission: FileLink | None
    upload_side: Side | None


class UploadLink(BaseModel):
    url: str


def files_path(student_id: UUID, homework_id: UUID) -> str:
    return f"/api/students/{student_id}/homework/{homework_id}/files"


async def _scope(
    session: SessionDep,
    user: CurrentUser,
    student_id: UUID,
    homework_id: UUID,
    *,
    lock: bool = False,
) -> tuple[Homework, Side | None]:
    student, facts = await students.get_student_for(
        session, user.id, student_id, Action.STUDENT_HOMEWORK
    )
    guardian = facts.effective_guardian(user.id)
    learner = student.user_id == user.id or (
        guardian is not None and GuardianPermission.HOMEWORK in guardian.permissions
    )
    tutorings = None if learner else {t.id for t in student.tutorings if t.tutor_id == user.id}
    row, tutoring = await find_homework(
        session, student_id, homework_id, tutoring_ids=tutorings, lock=lock
    )
    if tutoring.tutor_id == user.id:
        return row, "assignment"
    if learner and row.submitted_by_id == user.id and row.accepted is None:
        return row, "submission"
    return row, None


def _claims(row: Homework, side: Side, user_id: UUID) -> dict[str, str | None]:
    return {
        "typ": TOKEN_TYPE,
        "sub": str(user_id),
        "homework": str(row.id),
        "side": side,
        "submitted": row.submitted_at.isoformat()
        if side == "submission" and row.submitted_at
        else None,
    }


@router.get("")
async def list_files(
    student_id: UUID, homework_id: UUID, user: CurrentUser, session: SessionDep
) -> HomeworkFilesOut:
    _, side = await _scope(session, user, student_id, homework_id)
    rows = await session.execute(
        select(HomeworkFile.side, HomeworkFile.name).where(HomeworkFile.homework_id == homework_id)
    )
    links = {
        tag: FileLink(name=name, url=f"{files_path(student_id, homework_id)}/{tag}")
        for tag, name in rows
    }
    return HomeworkFilesOut(
        assignment=links.get("assignment"),
        submission=links.get("submission"),
        upload_side=side if side not in links else None,
    )


@router.post("/prepare")
async def prepare_upload(
    student_id: UUID, homework_id: UUID, body: FileIn, user: CurrentUser, session: SessionDep
) -> UploadLink:
    row, side = await _scope(session, user, student_id, homework_id)
    if side is None:
        raise ForbiddenError("homework_file_access", "This user cannot attach a file")
    if await session.get(HomeworkFile, (homework_id, side)) is not None:
        raise ConflictError("homework_file_exists", "This homework already has this attachment")
    token = jwt.encode(
        {**_claims(row, side, user.id), "name": body.name, "exp": utcnow() + timedelta(minutes=5)},
        get_settings().jwt_secret.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )
    return UploadLink(url=f"{files_path(student_id, homework_id)}/upload?token={token}")


@router.put("/upload", status_code=status.HTTP_204_NO_CONTENT)
async def upload(
    student_id: UUID,
    homework_id: UUID,
    request: Request,
    token: Annotated[str, Query(max_length=2500)],
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        raise ForbiddenError("homework_file_token", "Invalid upload link") from None
    if (payload.get("typ"), payload.get("sub"), payload.get("homework")) != (
        TOKEN_TYPE,
        str(user.id),
        str(homework_id),
    ):
        raise ForbiddenError("homework_file_token", "Invalid upload link")

    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BYTES:
            raise AppError("homework_file_too_large", "File exceeds 5 MiB", status_code=413)
        content.extend(chunk)
    if not content:
        raise AppError("homework_file_empty", "The file is empty", status_code=422)

    row, side = await _scope(session, user, student_id, homework_id, lock=True)
    if side is None or any(
        payload.get(key) != value for key, value in _claims(row, side, user.id).items()
    ):
        raise ForbiddenError(
            "homework_file_token", "This upload link no longer matches the homework"
        )
    if await session.get(HomeworkFile, (homework_id, side)) is not None:
        raise ConflictError("homework_file_exists", "This homework already has this attachment")
    session.add(
        HomeworkFile(
            homework_id=homework_id, side=side, name=payload["name"], content=bytes(content)
        )
    )
    audit.record(
        session,
        actor_id=user.id,
        action="homework.file_uploaded",
        entity_type="homework",
        entity_id=homework_id,
        on_behalf_of_student_id=student_id
        if side == "submission" and row.submitted_by_parent
        else None,
        data={"side": side},
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{side}", response_class=Response)
async def download(
    student_id: UUID, homework_id: UUID, side: Side, user: CurrentUser, session: SessionDep
) -> Response:
    await _scope(session, user, student_id, homework_id)
    row = (
        await session.execute(
            select(HomeworkFile.name, HomeworkFile.content).where(
                HomeworkFile.homework_id == homework_id, HomeworkFile.side == side
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("homework_file_not_found", "Attachment not found")
    name, content = row
    return Response(
        content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
