"""Domain Intelligence Facade delegating to the 3-Phase Autonomous Domain Research Agent.

Zero hardcoded industry terminology dictionaries: real-world industry knowledge is
acquired dynamically via external web research (`WebResearchClient`) and persisted in
PostgreSQL (`domain_knowledge_entries` & `project_domain_concepts`).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import CodeEntity, CodeRelationship, Project, Repository, User
from app.services.domain_research_agent import (
    INDUSTRY_HYPOTHESIS_SIGNALS,
    run_autonomous_domain_research,
)
from app.services.web_research_client import WebResearchClient


def build_domain_intelligence(
    *,
    db: Session,
    project: Project,
    user: User | None,
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    domain_models: list[dict[str, Any]],
    components: list[dict[str, Any]],
    workflows: list[dict[str, Any]],
    docs_text: str,
    force_refresh: bool = False,
    web_client: WebResearchClient | None = None,
) -> dict[str, Any]:
    """Run the 3-Phase Autonomous Domain Research Agent (Understand -> Web Research -> Map)."""
    return run_autonomous_domain_research(
        db=db,
        project=project,
        user=user,
        repos=repos,
        entities=entities,
        relationships=relationships,
        domain_models=domain_models,
        components=components,
        workflows=workflows,
        docs_text=docs_text,
        force_refresh=force_refresh,
        web_client=web_client,
    )


__all__ = ["INDUSTRY_HYPOTHESIS_SIGNALS", "build_domain_intelligence"]
