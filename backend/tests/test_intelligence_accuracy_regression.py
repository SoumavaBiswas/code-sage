"""4-Project Intelligence Accuracy Regression Suite.

Validates ALL FOUR core intelligence quality pillars across 4 real, diverse codebases
(zero hardcoding of their structures or assumptions):
  1. Estate Intelligence (Real Estate & Property + Event-Driven Workers + Neo4j/Kafka/pgvector)
  2. Nexus AI (Full-Stack Conversational AI Modular Monolith + Celery + ChromaDB + LiteLLM)
  3. Resonance AI (Travel & Hospitality Voice Platform + Celery + Exotel + WhatsApp)
  4. CodeSage itself (Self-analysis regression of `/home/soumava/Antigravity Projects/code-sage`)

Pillars tested:
  1. Workflow Reconstruction: actual method calls, data exchanges, sync/async arrows,
     persistence operations, Mermaid `alt Error (...)` branches, keyword-safe participant IDs,
     and verified vs statically inferred step classification.
  2. Domain Research Quality: authoritative Tier 1-4 ranking preference, zero geopolitical/off-domain
     pollution, and entity/relationship/workflow cross-validation (`domain_validation`).
  3. Multi-Evidence Semantic Validation: 6-category deployment boundary accuracy (never confusing
     in-process Python modules with microservices), multi-evidence pattern calibration, and
     runtime-config vs static-AST vs inferred relationship counts.
  4. Adaptive KT & Misconception Detection: live detection & correction of Module-vs-Microservice,
     Domain-vs-Software-Term, Sync-vs-Async, and Data-Ownership misconceptions + progressive
     Tier 1 -> Tier 2 -> Tier 3 mastery knowledge checks.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Lesson, Project, QuizQuestion, User, WorkspaceConfiguration
from app.services.indexing_service import index_project_sync
from app.services.system_understanding_engine import build_system_knowledge_model
from app.services.workflows.assessment_workflow import (
    build_progressive_next_check,
    detect_engineering_misconceptions,
    run_assessment_workflow,
)
from app.services.workflows.curriculum_workflow import run_curriculum_workflow
from app.services.workflows.teaching_workflow import run_teaching_workflow

CODESAGE_ROOT = Path(__file__).resolve().parents[2]


def _get_live_project_by_name(db, name_substr: str) -> Project | None:
    return db.scalar(select(Project).where(Project.name.ilike(f"%{name_substr}%")))


def _refresh_live_project(db, proj: Project) -> dict:
    user = db.get(User, proj.user_id)
    model = build_system_knowledge_model(db, proj, user=user, force_refresh_domain=False)
    proj.architecture_summary = {
        **(proj.architecture_summary or {}),
        "architecture_style": model["architecture_style"],
        "system_model": model,
    }
    db.add(proj)
    db.commit()
    run_curriculum_workflow(db, proj, user=user)
    return model


def _assert_workflow_quality(project_name: str, workflows: list[dict]) -> None:
    assert len(workflows) >= 1, f"{project_name}: expected at least 1 discovered workflow"
    for wf in workflows:
        mmd = wf.get("sequence_mermaid") or ""
        assert mmd.startswith("sequenceDiagram"), f"{project_name}/{wf['name']}: missing sequenceDiagram"
        # Keyword-safe P0, P1 participant IDs (never raw `participant create as create`!)
        assert "participant P0 as " in mmd, f"{project_name}/{wf['name']}: must use safe P0..Pn participant IDs"
        assert "participant create as" not in mmd.lower()
        assert "participant end as" not in mmd.lower()
        # Noise utility helpers must NOT appear as separate participants
        assert "as utc_now" not in mmd
        assert "as get_settings" not in mmd
        # Error types must be in `alt Error (...)` branch, NEVER happy-path participants!
        for err in wf.get("error_paths") or []:
            assert f"as {err['name']}" not in mmd, f"{project_name}/{wf['name']}: error {err['name']} leaked as happy-path participant"
        if wf.get("error_paths"):
            assert "alt Error (" in mmd, f"{project_name}/{wf['name']}: error_paths present but missing `alt Error` branch"
        # Explicit verified vs inferred evidence summary
        es = wf.get("evidence_summary") or {}
        assert es.get("verified_static_steps", 0) >= 1
        assert "runtime_note" in es


def test_regression_estate_nexus_resonance_four_pillars():
    """Validate all 4 pillars across Estate Intelligence, Nexus AI, and Resonance AI."""
    db = SessionLocal()
    try:
        ei = _get_live_project_by_name(db, "estate-intelligence")
        nx = _get_live_project_by_name(db, "nexus-ai")
        rs = _get_live_project_by_name(db, "resonance-ai")
        if not (ei and nx and rs):
            pytest.skip("Live validation projects (estate-intelligence, nexus-ai, resonance-ai) not present in DB.")

        # --- 1. ESTATE INTELLIGENCE ---
        ei_model = _refresh_live_project(db, ei)
        _assert_workflow_quality("estate-intelligence", ei_model["workflows"])
        # Domain accuracy + Lesson 1 clean of China AI / AI Developer Platform pollution
        assert ei_model["domain_intelligence"]["industry"]["primary_domain_id"] == "real_estate"
        ei_l1 = db.scalars(select(Lesson).where(Lesson.project_id == ei.id).order_by(Lesson.order_index)).first()
        ei_s0 = str(((ei_l1.content_json or {}).get("kt_steps") or [{}])[0].get("narrative", "")).lower()
        assert "real estate" in ei_s0
        assert "chinese government" not in ei_s0 and "ai & developer" not in ei_s0
        # Entity/workflow cross-validation metadata present on concepts
        ei_concepts = ei_model["domain_intelligence"]["concepts"]
        assert any((c.get("domain_validation") or {}).get("evidence_count", 0) >= 3 for c in ei_concepts)
        # Deployment boundary truth: single backend container + in-process modules
        ei_b = ei_model["service_map"]["service_communication_graph"]["deployment_boundaries"]
        assert not ei_b["is_multi_service_deployment"]
        assert len(ei_b["application_modules"]) >= 3
        assert len(ei_b["infrastructure_services"]) >= 4
        # Multi-evidence semantic validation present
        ei_sv = ei_model["semantic_validation"]
        assert ei_sv["overall_evidence_score"] >= 0.5
        assert ei_sv["workflows"]["workflows_with_persistence_or_async"] >= 1

        # --- 2. NEXUS AI ---
        nx_model = _refresh_live_project(db, nx)
        _assert_workflow_quality("nexus-ai", nx_model["workflows"])
        # Must NOT be misclassified as Microservices Architecture!
        assert nx_model["system_archetype"]["archetype_id"] == "modular_monolith"
        nx_b = nx_model["service_map"]["service_communication_graph"]["deployment_boundaries"]
        assert not nx_b["is_multi_service_deployment"]
        # AuthService / ChatService / DocumentService must be in-process Application Modules, NOT Deployed Services!
        app_mods_low = " ".join(nx_b["application_modules"]).lower()
        assert "auth" in app_mods_low and "chat" in app_mods_low and "document" in app_mods_low
        # ChromaDB & LiteLLM Proxy must be Infrastructure Services!
        infra_low = " ".join(nx_b["infrastructure_services"]).lower()
        assert "postgres" in infra_low and "redis" in infra_low and "chroma" in infra_low
        # Workflow error path extraction (BadRequestError / ConflictError / UnauthorizedError / RateLimitError)
        assert any(wf.get("error_paths") for wf in nx_model["workflows"])
        assert nx_model["semantic_validation"]["overall_evidence_score"] >= 0.5

        # --- 3. RESONANCE AI ---
        rs_model = _refresh_live_project(db, rs)
        _assert_workflow_quality("resonance-ai", rs_model["workflows"])
        assert rs_model["domain_intelligence"]["industry"]["primary_domain_id"] == "hospitality"
        rs_b = rs_model["service_map"]["service_communication_graph"]["deployment_boundaries"]
        assert not rs_b["is_multi_service_deployment"]
        assert len(rs_b["external_systems"]) >= 3
        assert any(wf.get("error_paths") for wf in rs_model["workflows"])
        assert any(wf.get("persistence_ops") for wf in rs_model["workflows"])
        assert rs_model["semantic_validation"]["overall_evidence_score"] >= 0.5

        # --- 4. ADAPTIVE KT: MISCONCEPTION DETECTION & PROGRESSIVE CHECKS ---
        # (a) Module vs Microservice misconception on Nexus AI
        nx_user = db.get(User, nx.user_id)
        mis_micro = run_teaching_workflow(
            db=db,
            user=nx_user,
            project=nx,
            lesson_id=None,
            conversation_id=None,
            user_message="So AuthService is a separate microservice container talking over HTTP to ChatService, right?",
            action_type="question",
            difficulty_mode="beginner",
        )
        assert "in-process" in mis_micro["message"].content.lower()
        assert "not" in mis_micro["message"].content.lower()

        # (b) Domain vs Software term misconception on Estate Intelligence
        ei_user = db.get(User, ei.user_id)
        mis_dom = run_teaching_workflow(
            db=db,
            user=ei_user,
            project=ei,
            lesson_id=None,
            conversation_id=None,
            user_message="In this codebase, Agent means an AI agent running LLMs, right?",
            action_type="question",
            difficulty_mode="beginner",
        )
        assert "real estate" in mis_dom["message"].content.lower()

        # (c) Sync vs Async misconception on Resonance AI
        mis_async = detect_engineering_misconceptions(
            learner_text="The outbound call executes synchronously and blocks the HTTP response until the worker finishes.",
            project_name=rs.name,
            sys_model=rs_model,
        )
        assert mis_async is not None and mis_async["misconception_type"] == "sync_vs_async"

        # (d) Progressive mastery check tiers (Tier 1 -> Tier 2 -> Tier 3)
        t1, c1 = build_progressive_next_check(confidence=0.25, project_name=nx.name, lesson_title="Auth & Chat", sys_model=nx_model)
        t2, c2 = build_progressive_next_check(confidence=0.60, project_name=nx.name, lesson_title="Auth & Chat", sys_model=nx_model)
        t3, c3 = build_progressive_next_check(confidence=0.90, project_name=nx.name, lesson_title="Auth & Chat", sys_model=nx_model)
        assert t1 == "tier_1_foundational" and c1["difficulty"] == "foundational"
        assert t2 == "tier_2_applied_trace" and c2["difficulty"] == "applied"
        assert t3 == "tier_3_failure_and_impact" and c3["difficulty"] == "advanced"

        # (e) Assessment workflow detects misconception on open-ended learner response and returns progressive check
        nx_lesson = db.scalars(select(Lesson).where(Lesson.project_id == nx.id).order_by(Lesson.order_index)).first()
        q = QuizQuestion(
            project_id=nx.id,
            lesson_id=nx_lesson.id,
            concept_id=nx_lesson.concept_id,
            question_type="explain",
            difficulty="beginner",
            prompt="How does AuthService interact with ChatService inside Nexus AI?",
            options=[],
            correct_answer="AuthService and ChatService are in-process application modules inside the single backend container.",
            explanation="Both live inside the backend application process and call each other in memory.",
        )
        db.add(q)
        db.flush()
        eval_res = run_assessment_workflow(
            db=db,
            user=nx_user,
            project=nx,
            question=q,
            user_answer="AuthService is a separate microservice in its own container communicating over HTTP.",
        )
        assert eval_res["is_correct"] is False
        assert eval_res["misconception_type"] == "module_vs_microservice"
        assert eval_res["progressive_next_check"] is not None
        # Clean up temporary quiz question
        db.delete(q)
        db.commit()
    finally:
        db.close()


def test_regression_codesage_self_analysis():
    """4th Diverse Regression Case: CodeSage analyzing ITSELF (zero hardcoding!)."""
    db = SessionLocal()
    uid = uuid.uuid4().hex[:8]
    user_id = None
    project_id = None
    try:
        user = User(
            email=f"selfcheck-{uid}@codesage.dev",
            username=f"selfcheck_{uid}",
            full_name="Self Regression Tester",
            password_hash=hash_password("SelfPass123!"),
        )
        db.add(user)
        db.flush()
        user_id = user.id

        project = Project(
            user_id=user.id,
            name="CodeSage-SelfCheck",
            description="Self-analysis regression of CodeSage",
            source_type="local_workspace",
            local_path=str(CODESAGE_ROOT),
            status="pending",
        )
        db.add(project)
        db.flush()
        project_id = project.id
        db.add(WorkspaceConfiguration(project_id=project.id, root_path=str(CODESAGE_ROOT), excluded_repos=[]))
        db.commit()
    finally:
        db.close()

    try:
        res = index_project_sync(project_id, incremental=False)
        assert res["status"] == "ready"

        db = SessionLocal()
        try:
            proj = db.get(Project, project_id)
            assert proj is not None
            sm = (proj.architecture_summary or {}).get("system_model") or {}

            # 1. Accurate Archetype (Full-Stack Modular Monolith, NOT Microservices!)
            assert sm["system_archetype"]["archetype_id"] == "modular_monolith"

            # 2. Deployment Boundaries cleanly distinguish Postgres/Redis infra vs in-process modules
            b = sm["service_map"]["service_communication_graph"]["deployment_boundaries"]
            assert not b["is_multi_service_deployment"]
            infra_low = " ".join(b["infrastructure_services"]).lower()
            assert "postgres" in infra_low and "redis" in infra_low

            # 3. Workflow reconstruction quality on CodeSage's own FastAPI/Next.js codebase
            _assert_workflow_quality("CodeSage", sm["workflows"])

            # 4. Multi-evidence semantic validation report populated & honest
            sv = sm["semantic_validation"]
            assert sv["overall_evidence_score"] >= 0.45
            assert sv["workflows"]["verified_static_steps"] >= 2
            # Design patterns calibrated with evidence_count
            for pat in sm.get("design_patterns") or []:
                assert "evidence_count" in pat and "validation_status" in pat
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            if project_id:
                p = db.get(Project, project_id)
                if p:
                    db.delete(p)
            if user_id:
                u = db.get(User, user_id)
                if u:
                    db.delete(u)
            db.commit()
        finally:
            db.close()
