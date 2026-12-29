"""Celery application for resilient background indexing jobs with retries."""

from __future__ import annotations

from celery import Celery

from app.core.config import settings
from app.services.indexing_service import index_project_sync

celery_app = Celery(
    "codesage",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)


@celery_app.task(
    name="codesage.index_project",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
)
def index_project_task(self, project_id: str, incremental: bool = False):
    return index_project_sync(project_id=project_id, incremental=incremental)
