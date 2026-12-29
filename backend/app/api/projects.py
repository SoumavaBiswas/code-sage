"""Projects, Repositories, GitHub/Local Discovery, Indexing, and Code Explorer endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_user_project
from app.core.config import settings
from app.core.database import get_db
from app.core.security import decrypt_secret, redact_secrets, validate_github_url
from app.models import (
    CodeChunk,
    CodeEntity,
    CodeRelationship,
    IndexedCommit,
    LearnerProgress,
    Lesson,
    Project,
    Repository,
    User,
    WorkspaceConfiguration,
)
from app.schemas.schemas import (
    GitHubOrgInspectRequest,
    GitHubRepoInspectRequest,
    IndexStatusResponse,
    LocalDirectoryBrowseRequest,
    LocalWorkspaceScanRequest,
    ProjectCreate,
    ProjectResponse,
    RepositoryAddRequest,
    RepositoryResponse,
    RepositoryUpdateRequest,
)
from app.services.github_service import (
    GitHubError,
    inspect_organization,
    inspect_repository,
)
from app.services.indexing_service import index_project_sync
from app.services.local_workspace_service import (
    browse_local_directory,
    discover_local_repositories,
    is_file_excluded,
)
from app.services.system_understanding_engine import build_system_knowledge_model

router = APIRouter(tags=["projects"])


def _trigger_indexing(background_tasks: BackgroundTasks, project_id: str, incremental: bool = False) -> None:
    if settings.USE_CELERY:
        from app.workers.celery_app import index_project_task

        index_project_task.delay(project_id, incremental=incremental)
    else:
        background_tasks.add_task(index_project_sync, project_id, incremental)


def _serialize_project(db: Session, project: Project, user_id: str) -> ProjectResponse:
    repos = db.scalars(
        select(Repository).where(Repository.project_id == project.id).order_by(Repository.name)
    ).all()
    lesson_count = db.scalar(select(func.count(Lesson.id)).where(Lesson.project_id == project.id)) or 0
    completed_count = (
        db.scalar(
            select(func.count(LearnerProgress.id)).where(
                LearnerProgress.project_id == project.id,
                LearnerProgress.user_id == user_id,
                LearnerProgress.status == "completed",
            )
        )
        or 0
    )
    entity_count = db.scalar(select(func.count(CodeEntity.id)).where(CodeEntity.project_id == project.id)) or 0

    return ProjectResponse(
        id=project.id,
        user_id=project.user_id,
        name=project.name,
        description=project.description,
        source_type=project.source_type,
        source_url=project.source_url,
        local_path=project.local_path,
        default_branch=project.default_branch,
        status=project.status,
        index_stage=project.index_stage,
        index_progress=project.index_progress,
        index_error=project.index_error,
        architecture_summary=project.architecture_summary or {},
        tech_stack=project.tech_stack or {},
        version=project.version,
        last_indexed_at=project.last_indexed_at,
        created_at=project.created_at,
        updated_at=project.updated_at,
        repositories=[RepositoryResponse.model_validate(r) for r in repos],
        lesson_count=lesson_count,
        completed_lesson_count=completed_count,
        entity_count=entity_count,
    )


# --- Discovery Endpoints (GitHub Repo, GitHub Org, Local Workspace) ---

@router.post("/api/discovery/github/repo")
async def discover_github_repo(
    payload: GitHubRepoInspectRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    token = decrypt_secret(current_user.encrypted_github_token)
    try:
        return await inspect_repository(payload.url, token=token)
    except (ValueError, GitHubError) as exc:
        code = getattr(exc, "status_code", 400)
        raise HTTPException(status_code=code, detail=str(exc))


@router.post("/api/discovery/github/org")
async def discover_github_org(
    payload: GitHubOrgInspectRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    token = decrypt_secret(current_user.encrypted_github_token)
    try:
        return await inspect_organization(payload.org, token=token)
    except (ValueError, GitHubError) as exc:
        code = getattr(exc, "status_code", 400)
        raise HTTPException(status_code=code, detail=str(exc))


@router.post("/api/discovery/local/browse")
def browse_local_folder(
    payload: LocalDirectoryBrowseRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return browse_local_directory(payload.path)


@router.post("/api/discovery/local/scan")
def scan_local_workspace(
    payload: LocalWorkspaceScanRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return discover_local_repositories(payload.path, max_depth=payload.max_depth)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Project CRUD & Indexing ---

@router.post("/api/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    gh_token = decrypt_secret(current_user.encrypted_github_token)

    project = Project(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description,
        source_type=payload.source_type,
        source_url=payload.source_url,
        local_path=payload.local_path,
        default_branch=payload.branch,
        status="created",
    )
    db.add(project)
    db.flush()

    if payload.source_type == "github_repo":
        if not payload.source_url:
            raise HTTPException(status_code=400, detail="source_url is required for GitHub Repository projects.")
        try:
            meta = await inspect_repository(payload.source_url, token=gh_token)
        except (ValueError, GitHubError) as exc:
            db.rollback()
            raise HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))

        branch = payload.branch or meta["default_branch"]
        project.source_url = meta["url"]
        project.default_branch = branch
        if not project.description and meta.get("description"):
            project.description = meta["description"]

        db.add(
            Repository(
                project_id=project.id,
                name=meta["name"],
                full_name=meta["full_name"],
                url=meta["url"],
                default_branch=meta["default_branch"],
                current_branch=branch,
                is_private=meta["is_private"],
                primary_language=meta["primary_language"],
                languages=meta["languages"],
                metadata_json={"stars": meta["stars"], "branches": meta["branches"]},
            )
        )

    elif payload.source_type == "github_org":
        if not payload.source_url:
            raise HTTPException(status_code=400, detail="Organization URL or name is required.")
        try:
            org_meta = await inspect_organization(payload.source_url, token=gh_token)
        except (ValueError, GitHubError) as exc:
            db.rollback()
            raise HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))

        project.source_url = org_meta["html_url"]
        repos_to_add = org_meta["repositories"]
        if payload.selected_repos:
            selected_set = set(payload.selected_repos)
            repos_to_add = [
                r for r in repos_to_add if r["name"] in selected_set or r["full_name"] in selected_set
            ]
        else:
            # Cap default all-repo auto-selection sensibly while allowing adding more anytime
            repos_to_add = repos_to_add[:10]

        if not repos_to_add:
            db.rollback()
            raise HTTPException(status_code=400, detail="No matching repositories found in that GitHub organization.")

        for r in repos_to_add:
            db.add(
                Repository(
                    project_id=project.id,
                    name=r["name"],
                    full_name=r["full_name"],
                    url=r["url"],
                    default_branch=r["default_branch"],
                    current_branch=r["default_branch"],
                    is_private=r["is_private"],
                    primary_language=r["primary_language"],
                    metadata_json={"stars": r["stars"], "description": r["description"]},
                )
            )

    elif payload.source_type == "local_workspace":
        if not payload.local_path:
            raise HTTPException(status_code=400, detail="local_path is required for Local Workspace projects.")
        try:
            scan = discover_local_repositories(payload.local_path)
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=400, detail=str(exc))

        if not scan["repositories"]:
            db.rollback()
            raise HTTPException(status_code=400, detail="No Git repositories or indexable source files found in that folder.")

        project.local_path = scan["root_path"]
        excluded_set = set(payload.excluded_repos)

        db.add(
            WorkspaceConfiguration(
                project_id=project.id,
                root_path=scan["root_path"],
                excluded_repos=list(excluded_set),
                agent_url=settings.LOCAL_AGENT_URL,
            )
        )

        for item in scan["repositories"]:
            is_exc = item["name"] in excluded_set or item["local_path"] in excluded_set
            db.add(
                Repository(
                    project_id=project.id,
                    name=item["name"],
                    full_name=item["relative_path"],
                    local_path=item["local_path"],
                    default_branch=item["default_branch"],
                    current_branch=item["current_branch"],
                    commit_sha=item["commit_sha"],
                    remote_origin=item["remote_origin"],
                    is_submodule=item["is_submodule"],
                    is_excluded=is_exc,
                    primary_language=item["primary_language"],
                    languages=item["languages"],
                    frameworks=item["frameworks"],
                    file_count=item["file_count"],
                )
            )

    if payload.auto_index:
        project.status = "indexing"
        project.index_stage = "Queued for indexing"
        project.index_progress = 2

    db.commit()
    db.refresh(project)

    if payload.auto_index:
        _trigger_indexing(background_tasks, project.id, incremental=False)

    return _serialize_project(db, project, current_user.id)


@router.get("/api/projects", response_model=list[ProjectResponse])
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    projects = db.scalars(
        select(Project).where(Project.user_id == current_user.id).order_by(Project.updated_at.desc())
    ).all()
    return [_serialize_project(db, p, current_user.id) for p in projects]


@router.get("/api/projects/{project_id}", response_model=ProjectResponse)
def get_project(
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    return _serialize_project(db, project, current_user.id)


@router.get("/api/projects/{project_id}/system-model")
def get_project_system_model(
    refresh: bool = Query(default=False, description="Force recomputing Stage A System Knowledge Model"),
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the unified Stage A System Knowledge Model (Architecture, Service Map, Domain Intel, Tech Intel, Patterns, Workflows, Review)."""
    existing = (project.architecture_summary or {}).get("system_model")
    if (
        existing
        and existing.get("domain_intelligence")
        and (existing["domain_intelligence"].get("research_metadata") is not None)
        and existing.get("architecture_blueprint")
        and (existing["architecture_blueprint"].get("flow_board") is not None)
        and ((existing.get("service_map") or {}).get("service_communication_graph") is not None)
        and not refresh
    ):
        return existing
    if project.status != "ready":
        raise HTTPException(status_code=400, detail="Project must finish indexing before generating the System Knowledge Model.")
    model = build_system_knowledge_model(db, project, user=current_user, force_refresh_domain=refresh)
    project.architecture_summary = {
        **(project.architecture_summary or {}),
        "architecture_style": model["architecture_style"],
        "system_model": model,
    }
    db.add(project)
    db.commit()
    return model


@router.get("/api/projects/{project_id}/domain-intelligence")
def get_project_domain_intelligence(
    refresh: bool = Query(default=False),
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the dedicated Autonomous Web-Researched Domain Intelligence model for this project."""
    model = get_project_system_model(refresh=refresh, project=project, current_user=current_user, db=db)
    return model.get("domain_intelligence") or {"industry": {}, "industry_workflows": [], "concepts": [], "total_concepts": 0, "research_metadata": {}}


@router.post("/api/projects/{project_id}/domain-intelligence/research")
def trigger_domain_web_research(
    industry_override: str | None = Query(
        default=None,
        description="Optional explicit external business domain id (e.g. real_estate, finance, hospitality, healthcare, insurance, ecommerce, logistics)",
    ),
    sync_lessons: bool = Query(
        default=True,
        description="Regenerate project curriculum lessons so Lesson 1 and domain references reflect the newly validated domain",
    ),
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Force fresh autonomous web research for this project's industry and business concepts."""
    if industry_override is not None:
        project.architecture_summary = {
            **(project.architecture_summary or {}),
            "industry_override": industry_override.strip() or None,
        }
        db.add(project)
        db.commit()
    model = get_project_system_model(refresh=True, project=project, current_user=current_user, db=db)
    if sync_lessons:
        from app.services.workflows.curriculum_workflow import run_curriculum_workflow
        run_curriculum_workflow(db, project, user=current_user)
    return model.get("domain_intelligence") or {"industry": {}, "industry_workflows": [], "concepts": [], "total_concepts": 0, "research_metadata": {}}


@router.delete("/api/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> None:
    db.delete(project)
    db.commit()


@router.post("/api/projects/{project_id}/repositories", response_model=RepositoryResponse, status_code=201)
async def add_repository(
    payload: RepositoryAddRequest,
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    gh_token = decrypt_secret(current_user.encrypted_github_token)
    if payload.url:
        try:
            meta = await inspect_repository(payload.url, token=gh_token)
        except (ValueError, GitHubError) as exc:
            raise HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))
        repo = Repository(
            project_id=project.id,
            name=payload.name or meta["name"],
            full_name=meta["full_name"],
            url=meta["url"],
            default_branch=meta["default_branch"],
            current_branch=payload.branch or meta["default_branch"],
            is_private=meta["is_private"],
            is_excluded=payload.is_excluded,
            primary_language=meta["primary_language"],
            languages=meta["languages"],
        )
    elif payload.local_path:
        p = Path(payload.local_path).expanduser().resolve()
        if not p.exists() or not p.is_dir():
            raise HTTPException(status_code=400, detail="Local repository path does not exist.")
        repo = Repository(
            project_id=project.id,
            name=payload.name or p.name,
            local_path=str(p),
            current_branch=payload.branch or "local",
            default_branch=payload.branch or "local",
            is_excluded=payload.is_excluded,
        )
    else:
        raise HTTPException(status_code=400, detail="Provide either url or local_path.")

    db.add(repo)
    db.commit()
    db.refresh(repo)
    return RepositoryResponse.model_validate(repo)


@router.patch("/api/projects/{project_id}/repositories/{repo_id}", response_model=RepositoryResponse)
def update_repository(
    repo_id: str,
    payload: RepositoryUpdateRequest,
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    repo = db.get(Repository, repo_id)
    if not repo or repo.project_id != project.id:
        raise HTTPException(status_code=404, detail="Repository not found.")
    if payload.is_excluded is not None:
        repo.is_excluded = payload.is_excluded
        ws_cfg = db.scalar(select(WorkspaceConfiguration).where(WorkspaceConfiguration.project_id == project.id))
        if ws_cfg:
            exc_list = set(ws_cfg.excluded_repos or [])
            if payload.is_excluded:
                exc_list.add(repo.name)
            else:
                exc_list.discard(repo.name)
                if repo.local_path:
                    exc_list.discard(repo.local_path)
            ws_cfg.excluded_repos = sorted(exc_list)
    if payload.current_branch is not None:
        repo.current_branch = payload.current_branch
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return RepositoryResponse.model_validate(repo)


@router.post("/api/projects/{project_id}/index")
def trigger_project_index(
    background_tasks: BackgroundTasks,
    incremental: bool = Query(default=False),
    sync: bool = Query(default=False, description="Execute synchronously and wait for completion"),
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project.status = "indexing"
    project.index_stage = "Starting incremental rescan" if incremental else "Starting full indexing"
    project.index_progress = 3
    project.index_error = None
    db.add(project)
    db.commit()

    if sync:
        return index_project_sync(project.id, incremental=incremental)

    _trigger_indexing(background_tasks, project.id, incremental=incremental)
    return {
        "project_id": project.id,
        "status": "indexing",
        "incremental": incremental,
        "message": "Indexing pipeline started.",
    }


@router.get("/api/projects/{project_id}/index-status", response_model=IndexStatusResponse)
def get_index_status(
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> IndexStatusResponse:
    entity_count = db.scalar(select(func.count(CodeEntity.id)).where(CodeEntity.project_id == project.id)) or 0
    chunk_count = db.scalar(select(func.count(CodeChunk.id)).where(CodeChunk.project_id == project.id)) or 0
    rel_count = db.scalar(select(func.count(CodeRelationship.id)).where(CodeRelationship.project_id == project.id)) or 0
    lesson_count = db.scalar(select(func.count(Lesson.id)).where(Lesson.project_id == project.id)) or 0
    recent_commits = db.scalars(
        select(IndexedCommit).where(IndexedCommit.project_id == project.id).order_by(IndexedCommit.indexed_at.desc()).limit(5)
    ).all()

    return IndexStatusResponse(
        project_id=project.id,
        status=project.status,
        stage=project.index_stage,
        progress=project.index_progress,
        error=project.index_error,
        last_indexed_at=project.last_indexed_at,
        stats={
            "entities": entity_count,
            "chunks": chunk_count,
            "relationships": rel_count,
            "lessons": lesson_count,
            "recent_indexed_commits": [
                {
                    "branch": c.branch,
                    "commit_sha": c.commit_sha,
                    "files_added": len(c.files_added or []),
                    "files_modified": len(c.files_modified or []),
                    "files_deleted": len(c.files_deleted or []),
                    "affected_lessons": len(c.affected_lessons or []),
                    "indexed_at": c.indexed_at.isoformat(),
                }
                for c in recent_commits
            ],
        },
    )


# --- Code Explorer Endpoints ---

@router.get("/api/projects/{project_id}/explorer/entities")
def list_code_entities(
    entity_type: str | None = Query(default=None),
    language: str | None = Query(default=None),
    repository_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=120, ge=1, le=500),
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(CodeEntity).where(CodeEntity.project_id == project.id)
    if entity_type:
        stmt = stmt.where(CodeEntity.entity_type == entity_type)
    if language:
        stmt = stmt.where(CodeEntity.language == language)
    if repository_id:
        stmt = stmt.where(CodeEntity.repository_id == repository_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(CodeEntity.name.ilike(like), CodeEntity.file_path.ilike(like)))

    entities = db.scalars(stmt.order_by(CodeEntity.file_path, CodeEntity.start_line).limit(limit)).all()
    sym_names = [e.name for e in entities[:60]]

    rels = (
        db.scalars(
            select(CodeRelationship)
            .where(
                CodeRelationship.project_id == project.id,
                or_(
                    CodeRelationship.source_name.in_(sym_names),
                    CodeRelationship.target_name.in_(sym_names),
                ),
            )
            .limit(120)
        ).all()
        if sym_names
        else []
    )

    files = sorted({e.file_path for e in db.scalars(select(CodeEntity).where(CodeEntity.project_id == project.id)).all()})
    return {
        "files": files[:400],
        "entities": [
            {
                "id": e.id,
                "repository_id": e.repository_id,
                "entity_type": e.entity_type,
                "name": e.name,
                "qualified_name": e.qualified_name,
                "file_path": e.file_path,
                "start_line": e.start_line,
                "end_line": e.end_line,
                "language": e.language,
                "signature": e.signature,
                "docstring": e.docstring,
                "decorators": e.decorators,
                "complexity": e.complexity,
                "metadata": e.metadata_json,
            }
            for e in entities
        ],
        "relationships": [
            {
                "id": r.id,
                "source_name": r.source_name,
                "target_name": r.target_name,
                "relationship_type": r.relationship_type,
                "is_inferred": r.is_inferred,
                "confidence": r.confidence,
                "evidence_file": r.evidence_file,
                "evidence_line": r.evidence_line,
                "evidence_snippet": r.evidence_snippet,
            }
            for r in rels
        ],
    }


@router.get("/api/projects/{project_id}/explorer/file")
def read_project_file(
    file_path: str = Query(...),
    repository_id: str | None = Query(default=None),
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Safely read an indexed source file (strict path traversal guard + secret redaction)."""
    repo_stmt = select(Repository).where(Repository.project_id == project.id, Repository.is_excluded.is_(False))
    if repository_id:
        repo_stmt = repo_stmt.where(Repository.id == repository_id)
    repos = db.scalars(repo_stmt).all()

    for repo in repos:
        if not repo.local_path:
            continue
        root = Path(repo.local_path).resolve()
        candidate = (root / file_path).resolve()
        # Prevent path traversal outside repo root
        try:
            candidate.relative_to(root)
        except ValueError:
            continue
        if candidate.is_file() and not is_file_excluded(file_path, candidate):
            raw = candidate.read_text(encoding="utf-8", errors="ignore")
            redacted = redact_secrets(raw)
            file_entities = db.scalars(
                select(CodeEntity)
                .where(CodeEntity.repository_id == repo.id, CodeEntity.file_path == file_path)
                .order_by(CodeEntity.start_line)
            ).all()
            return {
                "file_path": file_path,
                "repository_id": repo.id,
                "repository_name": repo.name,
                "language": file_entities[0].language if file_entities else "text",
                "content": redacted[:120000],
                "line_count": redacted.count("\n") + 1,
                "entities": [
                    {
                        "id": e.id,
                        "name": e.name,
                        "entity_type": e.entity_type,
                        "start_line": e.start_line,
                        "end_line": e.end_line,
                        "signature": e.signature,
                    }
                    for e in file_entities
                ],
            }

    raise HTTPException(status_code=404, detail="Indexed source file not found or restricted.")
