"""GitHub webhook receiver for incremental commit-level re-indexing and lesson invalidation."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import logger
from app.core.security import verify_github_webhook_signature
from app.models import Repository
from app.services.indexing_service import index_project_sync

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_github_event: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_github_webhook_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid GitHub webhook signature.")

    payload = await request.json()
    if x_github_event == "ping":
        return {"status": "pong"}

    if x_github_event != "push":
        return {"status": "ignored", "event": x_github_event}

    repo_data = payload.get("repository", {})
    full_name = repo_data.get("full_name")
    html_url = repo_data.get("html_url")
    ref = payload.get("ref", "")
    branch = ref.removeprefix("refs/heads/") if ref.startswith("refs/heads/") else None

    if not full_name and not html_url:
        return {"status": "ignored", "reason": "No repository identifier in payload"}

    matching_repos = db.scalars(
        select(Repository).where(
            (Repository.full_name == full_name) | (Repository.url == html_url)
        )
    ).all()

    triggered_projects: set[str] = set()
    for repo in matching_repos:
        if branch and repo.current_branch and repo.current_branch != branch:
            continue
        triggered_projects.add(repo.project_id)

    for pid in triggered_projects:
        logger.info("webhook_trigger_incremental_index", project_id=pid, repo=full_name, branch=branch)
        if settings.USE_CELERY:
            from app.workers.celery_app import index_project_task

            index_project_task.delay(pid, incremental=True)
        else:
            background_tasks.add_task(index_project_sync, pid, True)

    return {
        "status": "accepted",
        "event": "push",
        "repository": full_name,
        "branch": branch,
        "triggered_projects": sorted(triggered_projects),
    }
