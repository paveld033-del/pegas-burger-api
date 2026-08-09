"""Celery application for durable background work."""

from celery import Celery

from app.core.config import get_settings
from app.core.sentry import setup_sentry

settings = get_settings()
if not settings.celery_broker_url or not settings.celery_result_backend:
    raise RuntimeError("CELERY_BROKER_URL and CELERY_RESULT_BACKEND must be configured")
setup_sentry(settings, for_celery=True)

celery_app = Celery(
    "pegas",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.system"],
)
celery_app.conf.update(
    broker_transport_options={"visibility_timeout": settings.celery_task_time_limit_seconds * 2},
    task_acks_late=True,
    task_ignore_result=True,
    task_reject_on_worker_lost=True,
    task_send_sent_event=True,
    task_time_limit=settings.celery_task_time_limit_seconds,
    task_track_started=True,
    timezone="UTC",
    worker_prefetch_multiplier=1,
    worker_send_task_events=True,
)
