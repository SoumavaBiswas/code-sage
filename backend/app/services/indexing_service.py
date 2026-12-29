"""13-step Codebase Indexing & Incremental Re-Indexing Pipeline.

Pipeline stages:
1. Repository discovery  2. File discovery  3. File filtering  4. Language detection
5. AST parsing  6. Symbol extraction  7. Dependency analysis  8. Relationship extraction
9. Code chunking  10. Embedding generation  11. Vector indexing (pgvector)
12. Architecture synthesis  13. Curriculum & glossary generation

Also supports incremental commit/file change indexing with selective chunk re-embedding
and automatic lesson outdated-impact invalidation."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.logging import logger
from app.core.security import decrypt_secret
from app.models import (
    CodeChunk,
    CodeEntity,
    CodeRelationship,
    IndexedCommit,
    Lesson,
    Project,
    Repository,
    User,
    WorkspaceConfiguration,
)
from app.services.github_service import clone_or_sync_repository
from app.services.local_workspace_service import (
    build_scan_manifest_and_diff,
    collect_repo_files,
    detect_frameworks,
    discover_local_repositories,
)
from app.services.parser_engine import (
    detect_cross_repository_relationships,
    parse_source_file,
)
from app.services.retrieval_service import chunk_source_file, embed_texts
from app.services.workflows.curriculum_workflow import run_curriculum_workflow

HTTP_URL_RE = re.compile(r"https?://([A-Za-z0-9_.-]+)(?::\d+)?")


def _update_project_stage(db: Session, project: Project, stage: str, progress: int, status: str = "indexing") -> None:
    project.status = status
    project.index_stage = stage
    project.index_progress = progress
    project.index_error = None
    db.add(project)
    db.commit()


def _invalidate_affected_lessons(
    db: Session,
    project_id: str,
    changed_files: list[str],
    changed_symbols: list[str],
    commit_sha: str | None,
) -> list[str]:
    """Mark lessons whose referenced files or symbols changed as potentially outdated."""
    if not changed_files and not changed_symbols:
        return []
    changed_file_set = set(changed_files)
    changed_sym_set = set(changed_symbols)
    affected_ids: list[str] = []

    lessons = db.scalars(select(Lesson).where(Lesson.project_id == project_id)).all()
    for lesson in lessons:
        l_files = set(lesson.relevant_files or [])
        l_syms = set(lesson.relevant_symbols or [])
        overlap_files = sorted(l_files.intersection(changed_file_set))
        overlap_syms = sorted(l_syms.intersection(changed_sym_set))
        if overlap_files or overlap_syms:
            lesson.is_outdated = True
            reason_parts = []
            if overlap_files:
                reason_parts.append(f"files changed: {', '.join(overlap_files[:3])}")
            if overlap_syms:
                reason_parts.append(f"symbols changed: {', '.join(overlap_syms[:3])}")
            if commit_sha:
                reason_parts.append(f"commit {commit_sha[:8]}")
            lesson.outdated_reason = "Code updated (" + "; ".join(reason_parts) + ")."
            affected_ids.append(lesson.id)
    db.flush()
    return affected_ids


def index_project_sync(project_id: str, incremental: bool = False) -> dict[str, Any]:
    """Run the full or incremental 13-step indexing pipeline for a project."""
    db: Session = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")
        user = db.get(User, project.user_id)
        gh_token = decrypt_secret(user.encrypted_github_token) if user else None
        llm_key = decrypt_secret(user.encrypted_llm_api_key) if user else None

        _update_project_stage(db, project, "1/13 Discovering repositories", 5)

        # Stage 1: Ensure repositories are discovered / synced
        if project.source_type == "local_workspace" and project.local_path:
            ws_cfg = db.scalar(select(WorkspaceConfiguration).where(WorkspaceConfiguration.project_id == project.id))
            excluded_set = set(ws_cfg.excluded_repos if ws_cfg else [])
            discovery = discover_local_repositories(project.local_path)
            existing_by_path = {
                r.local_path: r for r in db.scalars(select(Repository).where(Repository.project_id == project.id)).all()
            }
            for item in discovery["repositories"]:
                repo = existing_by_path.get(item["local_path"])
                if repo is None:
                    repo = Repository(
                        project_id=project.id,
                        name=item["name"],
                        full_name=item["relative_path"],
                        local_path=item["local_path"],
                        default_branch=item["default_branch"],
                        current_branch=item["current_branch"],
                        commit_sha=item["commit_sha"],
                        remote_origin=item["remote_origin"],
                        is_submodule=item["is_submodule"],
                        is_excluded=(item["name"] in excluded_set or item["local_path"] in excluded_set),
                        primary_language=item["primary_language"],
                        languages=item["languages"],
                        frameworks=item["frameworks"],
                        file_count=item["file_count"],
                    )
                    db.add(repo)
                else:
                    repo.current_branch = item["current_branch"]
                    repo.commit_sha = item["commit_sha"]
                    repo.remote_origin = item["remote_origin"]
                    repo.frameworks = item["frameworks"]
            if ws_cfg:
                ws_cfg.last_scan_at = datetime.now(timezone.utc)
            db.commit()

        repos = db.scalars(
            select(Repository).where(Repository.project_id == project.id, Repository.is_excluded.is_(False))
        ).all()
        if not repos:
            raise ValueError("No active repositories configured for this project.")

        # Clone/sync GitHub repositories safely
        repo_diffs: dict[str, dict[str, list[str]]] = {}
        repo_prev_shas: dict[str, str | None] = {}
        for idx, repo in enumerate(repos):
            if project.source_type in ("github_repo", "github_org") and repo.url:
                _update_project_stage(
                    db,
                    project,
                    f"1/13 Syncing GitHub repo {repo.name} ({idx + 1}/{len(repos)})",
                    min(20, 8 + idx * 4),
                )
                sync_info = clone_or_sync_repository(
                    project_id=project.id,
                    repo_name=repo.name,
                    repo_url=repo.url,
                    branch=repo.current_branch or repo.default_branch or project.default_branch,
                    token=gh_token,
                )
                repo.local_path = sync_info["local_path"]
                repo_prev_shas[repo.id] = sync_info["previous_sha"]
                repo.commit_sha = sync_info["commit_sha"]
                repo.current_branch = sync_info["current_branch"]
                repo_diffs[repo.id] = sync_info["changed_files"]
                db.add(repo)
                db.commit()

        _update_project_stage(db, project, "2-4/13 Discovering files & detecting languages", 25)

        ws_cfg = db.scalar(select(WorkspaceConfiguration).where(WorkspaceConfiguration.project_id == project.id))
        ws_manifest = dict(ws_cfg.scan_manifest) if ws_cfg and ws_cfg.scan_manifest else {}

        repo_summaries_for_cross: list[dict[str, Any]] = []
        total_entities_created = 0
        total_chunks_created = 0
        all_affected_lessons: list[str] = []

        for r_idx, repo in enumerate(repos):
            if not repo.local_path or not Path(repo.local_path).exists():
                continue
            repo_dir = Path(repo.local_path)
            files = collect_repo_files(repo_dir)
            frameworks = detect_frameworks(repo_dir)

            # Determine if incremental file-level indexing can run for this repo
            changed_info = repo_diffs.get(repo.id)
            if project.source_type == "local_workspace":
                prev_repo_manifest = ws_manifest.get(repo.id)
                new_repo_manifest, local_diff = build_scan_manifest_and_diff(repo_dir, prev_repo_manifest)
                ws_manifest[repo.id] = new_repo_manifest
                if incremental and prev_repo_manifest is not None:
                    changed_info = local_diff

            has_existing_entities = (
                db.scalar(select(CodeEntity.id).where(CodeEntity.repository_id == repo.id).limit(1)) is not None
            )
            do_incremental = (
                incremental
                and has_existing_entities
                and changed_info is not None
                and (changed_info["added"] or changed_info["modified"] or changed_info["deleted"])
            )

            files_to_parse = files
            if do_incremental and changed_info is not None:
                target_rels = set(changed_info["added"] + changed_info["modified"])
                deleted_rels = set(changed_info["deleted"])
                files_to_parse = [f for f in files if f["rel_path"] in target_rels]
                stale_rels = list(target_rels.union(deleted_rels))
                if stale_rels:
                    db.query(CodeEntity).filter(
                        CodeEntity.repository_id == repo.id, CodeEntity.file_path.in_(stale_rels)
                    ).delete(synchronize_session=False)
                    db.query(CodeChunk).filter(
                        CodeChunk.repository_id == repo.id, CodeChunk.file_path.in_(stale_rels)
                    ).delete(synchronize_session=False)
                    db.query(CodeRelationship).filter(
                        CodeRelationship.project_id == project.id, CodeRelationship.evidence_file.in_(stale_rels)
                    ).delete(synchronize_session=False)
                    db.flush()
            elif not incremental or not has_existing_entities:
                # Full clean re-index for this repository
                db.query(CodeRelationship).filter(CodeRelationship.project_id == project.id).delete(synchronize_session=False)
                db.query(CodeChunk).filter(CodeChunk.repository_id == repo.id).delete(synchronize_session=False)
                db.query(CodeEntity).filter(CodeEntity.repository_id == repo.id).delete(synchronize_session=False)
                db.flush()
            else:
                # Incremental requested, nothing changed
                files_to_parse = []

            _update_project_stage(
                db,
                project,
                f"5-8/13 AST parsing & extracting symbols in {repo.name} ({len(files_to_parse)} files)",
                35 + int(25 * (r_idx / max(1, len(repos)))),
            )

            lang_counts: dict[str, int] = {}
            total_lines = 0
            repo_imports: list[str] = []
            repo_http_targets: list[str] = []
            repo_produced_topics: list[str] = []
            repo_consumed_topics: list[str] = []
            changed_symbols_this_repo: list[str] = []

            all_chunks_pending: list[dict[str, Any]] = []
            entity_name_to_id: dict[str, str] = {}

            for f in files:
                lang = f["language"]
                if lang not in ("json", "yaml", "toml", "markdown"):
                    lang_counts[lang] = lang_counts.get(lang, 0) + 1

            for f in files_to_parse:
                try:
                    content = f["abs_path"].read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                total_lines += content.count("\n") + 1

                # Scan for service HTTP targets for cross-repo detection
                for m in HTTP_URL_RE.finditer(content):
                    host = m.group(1)
                    if host not in ("github.com", "localhost", "127.0.0.1", "www.w3.org", "schemas.openxmlformats.org"):
                        repo_http_targets.append(host)

                parsed = parse_source_file(f["rel_path"], f["language"], content)
                repo_imports.extend(parsed.imports)

                ent_objs: list[CodeEntity] = []
                for ent in parsed.entities:
                    if ent.entity_type == "event_producer" and ent.metadata.get("topic"):
                        repo_produced_topics.append(ent.metadata["topic"])
                    if ent.entity_type == "event_consumer" and ent.metadata.get("topic"):
                        repo_consumed_topics.append(ent.metadata["topic"])

                    obj = CodeEntity(
                        project_id=project.id,
                        repository_id=repo.id,
                        entity_type=ent.entity_type,
                        name=ent.name,
                        qualified_name=ent.qualified_name,
                        file_path=ent.file_path,
                        start_line=ent.start_line,
                        end_line=ent.end_line,
                        language=ent.language,
                        signature=ent.signature,
                        docstring=ent.docstring,
                        decorators=ent.decorators,
                        complexity=ent.complexity,
                        metadata_json={
                            **ent.metadata,
                            "design_patterns": parsed.design_patterns if ent.entity_type in ("module", "entrypoint") else [],
                            "integrations": parsed.integrations if ent.entity_type in ("module", "entrypoint") else [],
                            "resilience_signals": parsed.resilience_signals if ent.entity_type in ("module", "entrypoint") else {},
                        },
                    )
                    db.add(obj)
                    ent_objs.append(obj)
                    changed_symbols_this_repo.append(ent.name)

                db.flush()
                total_entities_created += len(ent_objs)
                for obj in ent_objs:
                    entity_name_to_id[obj.name] = obj.id

                for rel in parsed.relationships[:120]:
                    db.add(
                        CodeRelationship(
                            project_id=project.id,
                            source_entity_id=entity_name_to_id.get(rel.source_name),
                            target_entity_id=entity_name_to_id.get(rel.target_name),
                            source_repo_id=repo.id,
                            target_repo_id=repo.id,
                            source_name=rel.source_name,
                            target_name=rel.target_name,
                            relationship_type=rel.relationship_type,
                            is_inferred=rel.is_inferred,
                            confidence=rel.confidence,
                            evidence_file=rel.evidence_file,
                            evidence_line=rel.evidence_line,
                            evidence_snippet=rel.evidence_snippet,
                        )
                    )

                file_chunks = chunk_source_file(f["rel_path"], f["language"], content, parsed.entities)
                for ch in file_chunks:
                    ch["repository_id"] = repo.id
                    ch["entity_id"] = entity_name_to_id.get(ch.get("symbol_name") or "")
                    all_chunks_pending.append(ch)

            # Stages 9-11: Selective Embedding Generation & pgvector Indexing
            _update_project_stage(
                db,
                project,
                f"9-11/13 Generating embeddings & indexing {len(all_chunks_pending)} chunks in pgvector",
                65,
            )
            batch_size = 64
            for i in range(0, len(all_chunks_pending), batch_size):
                batch = all_chunks_pending[i : i + batch_size]
                vectors = embed_texts([b["content"] for b in batch], api_key=llm_key)
                for b, vec in zip(batch, vectors):
                    db.add(
                        CodeChunk(
                            project_id=project.id,
                            repository_id=b["repository_id"],
                            entity_id=b["entity_id"],
                            file_path=b["file_path"],
                            start_line=b["start_line"],
                            end_line=b["end_line"],
                            language=b["language"],
                            symbol_name=b["symbol_name"],
                            content=b["content"],
                            token_count=b["token_count"],
                            content_hash=b["content_hash"],
                            embedding=vec,
                            metadata_json=b["metadata_json"],
                        )
                    )
                total_chunks_created += len(batch)
                db.flush()

            # Extract README / product context (read-only, secret-redacted) for business domain KT
            readme_excerpt = ""
            for cand in ("README.md", "readme.md", "README.rst", "README.txt"):
                rp = repo_dir / cand
                if rp.is_file():
                    try:
                        from app.core.security import redact_secrets

                        readme_excerpt = redact_secrets(rp.read_text(encoding="utf-8", errors="ignore"))[:3500]
                    except OSError:
                        pass
                    break
            repo.metadata_json = {**(repo.metadata_json or {}), "readme_excerpt": readme_excerpt}

            # Update repository stats
            repo.file_count = len(files)
            if total_lines > 0:
                repo.line_count = total_lines
            repo.languages = lang_counts
            repo.primary_language = max(lang_counts, key=lang_counts.get) if lang_counts else repo.primary_language
            repo.frameworks = frameworks
            repo.last_indexed_at = datetime.now(timezone.utc)
            db.add(repo)

            # Record commit-level indexing metadata & invalidate affected lessons when incremental
            affected_for_repo: list[str] = []
            if do_incremental and changed_info:
                affected_for_repo = _invalidate_affected_lessons(
                    db,
                    project.id,
                    changed_info["added"] + changed_info["modified"] + changed_info["deleted"],
                    changed_symbols_this_repo,
                    repo.commit_sha,
                )
                all_affected_lessons.extend(affected_for_repo)

            db.add(
                IndexedCommit(
                    project_id=project.id,
                    repository_id=repo.id,
                    branch=repo.current_branch or repo.default_branch or "main",
                    commit_sha=repo.commit_sha or "local-workspace",
                    parent_sha=repo_prev_shas.get(repo.id),
                    files_added=changed_info["added"] if changed_info else [],
                    files_modified=changed_info["modified"] if changed_info else [],
                    files_deleted=changed_info["deleted"] if changed_info else [],
                    symbols_changed=changed_symbols_this_repo[:100],
                    affected_lessons=affected_for_repo,
                )
            )
            db.commit()

            repo_summaries_for_cross.append(
                {
                    "id": repo.id,
                    "name": repo.name,
                    "imports": repo_imports[:400],
                    "http_targets": list(set(repo_http_targets))[:80],
                    "produced_topics": list(set(repo_produced_topics)),
                    "consumed_topics": list(set(repo_consumed_topics)),
                }
            )

        # Persist updated workspace manifest
        if ws_cfg:
            ws_cfg.scan_manifest = ws_manifest
            ws_cfg.last_scan_at = datetime.now(timezone.utc)
            db.add(ws_cfg)
            db.commit()

        # Cross-repository dependency & service relationship synthesis (Multi-repo / Org)
        if len(repo_summaries_for_cross) > 1:
            cross_rels = detect_cross_repository_relationships(repo_summaries_for_cross)
            for cr in cross_rels:
                db.add(
                    CodeRelationship(
                        project_id=project.id,
                        source_repo_id=cr["source_repo_id"],
                        target_repo_id=cr["target_repo_id"],
                        source_name=cr["source_name"],
                        target_name=cr["target_name"],
                        relationship_type=cr["relationship_type"],
                        is_inferred=cr["is_inferred"],
                        confidence=cr["confidence"],
                        evidence_snippet=cr["evidence_snippet"],
                    )
                )
            db.commit()

        # Stages 12-13: Architecture Synthesis, Curriculum & Glossary Generation (LangGraph)
        if not incremental or not project.courses:
            _update_project_stage(db, project, "12-13/13 Synthesizing architecture, course & glossary", 85)
            course = run_curriculum_workflow(db, project, user=user)
            course_id = course.id
        else:
            course_id = project.courses[0].id if project.courses else None

        project.status = "ready"
        project.index_stage = "Completed"
        project.index_progress = 100
        project.index_error = None
        project.last_indexed_at = datetime.now(timezone.utc)
        project.version += 1
        db.add(project)
        db.commit()

        logger.info(
            "project_indexing_complete",
            project_id=project.id,
            incremental=incremental,
            entities=total_entities_created,
            chunks=total_chunks_created,
            affected_lessons=len(all_affected_lessons),
        )
        return {
            "project_id": project.id,
            "status": "ready",
            "entities_indexed": total_entities_created,
            "chunks_indexed": total_chunks_created,
            "course_id": course_id,
            "affected_lessons": all_affected_lessons,
        }
    except Exception as exc:
        logger.error("project_indexing_failed", project_id=project_id, error=str(exc))
        project = db.get(Project, project_id)
        if project:
            project.status = "error"
            project.index_stage = "Failed"
            project.index_error = str(exc)[:1000]
            db.add(project)
            db.commit()
        raise
    finally:
        db.close()
