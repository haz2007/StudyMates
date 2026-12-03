"""The Celery application: Redis as the broker, beat for periodic jobs.

celery -A app.workers.celery_app worker --loglevel=INFO
celery -A app.workers.celery_app beat --loglevel=INFO
"""

from celery import Celery

from app.core.config import get_settings

SYNC_CHECK_INTERVAL_SECONDS = 15 * 60

celery_app = Celery(
    "studymates",
    broker=get_settings().redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    timezone="UTC",
    task_ignore_result=True,
    # A job is acknowledged after it finishes: a worker that dies mid-sync is retried.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "sync-due-schedules": {
            "task": "schedule.sync_due",
            "schedule": SYNC_CHECK_INTERVAL_SECONDS,
        },
    },
)
