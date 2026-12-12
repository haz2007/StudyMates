from fastapi import APIRouter

from app.api.routes import (
    auth,
    guardian_links,
    health,
    homework,
    invitations,
    lessons,
    me,
    schedule,
    students,
    tutor,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(tutor.router)
api_router.include_router(students.router)
api_router.include_router(guardian_links.router)
api_router.include_router(invitations.router)
api_router.include_router(schedule.router)
api_router.include_router(lessons.router)
api_router.include_router(homework.router)
