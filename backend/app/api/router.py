from fastapi import APIRouter

from app.api.routes import (
    auth,
    guardian_links,
    health,
    homework,
    homework_files,
    homework_queue,
    invitations,
    lessons,
    me,
    notifications,
    payments,
    schedule,
    students,
    study,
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
api_router.include_router(study.router)
api_router.include_router(homework_files.router)
api_router.include_router(payments.router)
api_router.include_router(homework_queue.router)
api_router.include_router(notifications.router)
