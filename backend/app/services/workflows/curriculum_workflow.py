"""LangGraph Workflow-Centric Interactive KT Curriculum Engine.

Transforms CodeSage from a static codebase summarizer into an interactive
senior-engineer-led Knowledge Transfer (KT) platform:
- Business scenario first, code second.
- Progressive entity & workflow storytelling (NO static entity catalogues).
- Accurate classification (domain entities vs operational tables vs schemas vs frontend types vs infra).
- Verified CRUD ownership traced from actual DB create/read/update/delete calls (NOT imports).
- Diagram-first thinking (Mermaid erDiagram, sequenceDiagram, stateDiagram-v2, flowchart LR).
- Inline interactive checkpoints embedded inside progressive KT steps (`kt_steps`).
- Compact, expandable source references that support the narrative without cluttering it.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CodeChunk,
    CodeEntity,
    CodeRelationship,
    Concept,
    ConceptPrerequisite,
    Course,
    GlossaryEntry,
    Lesson,
    Project,
    Repository,
    User,
)
from app.services.diagram_engine import (
    build_architecture_diagram,
    build_er_diagram,
    build_sequence_diagram,
    build_state_diagram,
    resolve_model_relationships,
)
from app.services.llm_gateway import call_llm_json, evaluate_lesson_quality
from app.services.system_understanding_engine import build_system_knowledge_model


class CurriculumState(TypedDict, total=False):
    project_id: str
    project_name: str
    source_type: str
    system_model: dict[str, Any]
    repo_stats: dict[str, Any]
    architecture_summary: dict[str, Any]
    architecture_mermaid: str
    concepts: list[dict[str, Any]]
    prerequisites: list[tuple[str, str]]
    lessons_plan: list[dict[str, Any]]
    glossary_items: list[dict[str, Any]]
    validated: bool


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:120] or "concept"


def _humanize(name: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).replace("_", " ").replace("-", " ")
    return " ".join(w.capitalize() for w in spaced.split() if w)


def _extract_product_summary_from_readme(repos: list[Repository], project: Project) -> str:
    for r in repos:
        readme = (r.metadata_json or {}).get("readme_excerpt", "")
        if readme:
            paras = []
            for block in re.split(r"\n\s*\n", readme):
                cleaned = block.strip()
                if not cleaned or cleaned.startswith(("#", "![", "[![", "```", "|", "---", "<")):
                    continue
                cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
                if len(cleaned) >= 35:
                    paras.append(cleaned)
                if len(paras) >= 2:
                    break
            if paras:
                return " ".join(paras)[:700]
    return project.description or ""


def _order_domain_chain(
    domain_models: list[dict[str, Any]],
    resolved_edges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Order domain entities naturally along the parent -> child FK chain (e.g. Account -> Order -> LineItem)."""
    if not domain_models:
        return []
    by_name = {m["name"]: m for m in domain_models}
    in_deg: Counter[str] = Counter()
    children: dict[str, list[str]] = defaultdict(list)
    for e in resolved_edges:
        p, ch = e["parent"], e["child"]
        if p in by_name and ch in by_name:
            children[p].append(ch)
            in_deg[ch] += 1

    roots = [m["name"] for m in domain_models if in_deg[m["name"]] == 0]
    ordered_names: list[str] = []
    visited: set[str] = set()
    queue = list(roots)
    while queue:
        curr = queue.pop(0)
        if curr in visited:
            continue
        visited.add(curr)
        ordered_names.append(curr)
        for nxt in children.get(curr, []):
            if nxt not in visited:
                queue.append(nxt)
    for m in domain_models:
        if m["name"] not in visited:
            ordered_names.append(m["name"])
    return [by_name[n] for n in ordered_names if n in by_name]


def _make_compact_code_ref(
    db: Session,
    project_id: str,
    file_path: str,
    symbol: str | None = None,
    why_it_matters: str = "",
) -> dict[str, Any] | None:
    stmt = select(CodeChunk).where(CodeChunk.project_id == project_id, CodeChunk.file_path == file_path)
    if symbol:
        match = db.scalar(stmt.where(CodeChunk.symbol_name == symbol).limit(1))
    else:
        match = None
    if match is None:
        match = db.scalar(stmt.order_by(CodeChunk.start_line).limit(1))
    if match is None:
        return None
    sym_part = f" — `{match.symbol_name}`" if match.symbol_name else ""
    return {
        "label": f"{match.file_path}{sym_part}, lines {match.start_line}–{match.end_line}",
        "file_path": match.file_path,
        "symbol": match.symbol_name,
        "start_line": match.start_line,
        "end_line": match.end_line,
        "language": match.language,
        "why_it_matters": why_it_matters or f"Implements `{match.symbol_name or match.file_path}`.",
        "snippet": match.content[:1300],
    }


def _trace_workflow_sequence(
    entry: CodeEntity,
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
) -> tuple[list[dict[str, Any]], str | None]:
    """Reconstruct a verified multi-hop execution flow including actual CRUD DB ops and integrations."""
    steps: list[dict[str, Any]] = []
    seq_edges: list[tuple[str, str, str]] = []
    visited: set[str] = {entry.name}

    method = (entry.metadata_json or {}).get("http_method")
    route = (entry.metadata_json or {}).get("route_path")
    trigger_lbl = f"{method} {route}" if (method and route) else entry.name

    steps.append(
        {
            "step": 1,
            "actor": trigger_lbl,
            "file_path": entry.file_path,
            "symbol": entry.name,
            "line_range": f"L{entry.start_line}–L{entry.end_line}",
            "responsibility": (
                entry.docstring.splitlines()[0]
                if entry.docstring
                else f"Receives the `{trigger_lbl}` request and kicks off the workflow."
            ),
            "verified": True,
        }
    )
    seq_edges.append(("Client", entry.name, trigger_lbl))

    frontier: list[tuple[str, int]] = [(entry.name, 1)]
    while frontier and len(steps) < 7:
        curr, depth = frontier.pop(0)
        if depth > 2:
            continue
        for rel in outgoing_rels.get(curr, []):
            if rel.relationship_type not in (
                "api_invokes",
                "calls",
                "creates_record",
                "reads_record",
                "updates_record",
                "produces_event",
            ):
                continue
            target = rel.target_name
            if target in visited:
                continue
            t_ents = entities_by_name.get(target, [])
            is_crud = rel.relationship_type in ("creates_record", "reads_record", "updates_record")
            if is_crud and target not in domain_model_names and not t_ents:
                continue
            if not is_crud and not t_ents and rel.relationship_type != "produces_event":
                continue

            visited.add(target)
            t_ent = t_ents[0] if t_ents else None
            step_num = len(steps) + 1
            verb_map = {
                "creates_record": f"Creates a new `{target}` record in persistence",
                "reads_record": f"Looks up existing `{target}` state from persistence",
                "updates_record": f"Updates `{target}` status/state",
                "produces_event": f"Publishes async event `{target}`",
            }
            if t_ent:
                resp = (
                    verb_map.get(rel.relationship_type)
                    or (t_ent.docstring.splitlines()[0] if t_ent.docstring else f"Handles `{t_ent.name}` ({t_ent.entity_type}).")
                )
                steps.append(
                    {
                        "step": step_num,
                        "actor": t_ent.name,
                        "file_path": t_ent.file_path,
                        "symbol": t_ent.name,
                        "line_range": f"L{t_ent.start_line}–L{t_ent.end_line}",
                        "responsibility": resp,
                        "verified": not rel.is_inferred,
                    }
                )
                edge_lbl = rel.relationship_type.replace("_record", "").replace("_", " ")
                seq_edges.append((curr, t_ent.name, edge_lbl))
                if not is_crud:
                    frontier.append((t_ent.name, depth + 1))
            elif rel.relationship_type == "produces_event":
                steps.append(
                    {
                        "step": step_num,
                        "actor": f"Event:{target}",
                        "file_path": rel.evidence_file or entry.file_path,
                        "symbol": target,
                        "line_range": f"L{rel.evidence_line or 1}",
                        "responsibility": f"Publishes asynchronous event `{target}` for background processing.",
                        "verified": not rel.is_inferred,
                    }
                )
                seq_edges.append((curr, f"Event_{target}", f"publish {target}"))
            if len(steps) >= 7:
                break

    return steps, build_sequence_diagram(seq_edges)


def run_curriculum_workflow(db: Session, project: Project, user: User | None = None) -> Course:
    """Execute the workflow-centric interactive KT LangGraph curriculum pipeline."""

    repos = db.scalars(
        select(Repository).where(Repository.project_id == project.id, Repository.is_excluded.is_(False))
    ).all()
    entities = db.scalars(select(CodeEntity).where(CodeEntity.project_id == project.id)).all()
    relationships = db.scalars(select(CodeRelationship).where(CodeRelationship.project_id == project.id)).all()

    entities_by_type: dict[str, list[CodeEntity]] = defaultdict(list)
    entities_by_name: dict[str, list[CodeEntity]] = defaultdict(list)
    for e in entities:
        entities_by_type[e.entity_type].append(e)
        entities_by_name[e.name].append(e)

    outgoing_rels: dict[str, list[CodeRelationship]] = defaultdict(list)
    incoming_rels: dict[str, list[CodeRelationship]] = defaultdict(list)
    for rel in relationships:
        outgoing_rels[rel.source_name].append(rel)
        incoming_rels[rel.target_name].append(rel)

    # Strict separation: ONLY genuine persistent domain entities vs operational tables!
    all_db_models = entities_by_type.get("model", [])
    domain_model_entities = [
        m
        for m in all_db_models
        if (m.metadata_json or {}).get("classification") != "operational_model"
        and m.name not in ("Base", "DeclarativeBase")
        and m.language not in ("typescript", "tsx", "javascript")
    ]
    operational_model_entities = [
        m for m in all_db_models if (m.metadata_json or {}).get("classification") == "operational_model"
    ]
    if not domain_model_entities and all_db_models:
        domain_model_entities = [m for m in all_db_models if m.name not in ("Base", "DeclarativeBase")]

    domain_model_names = {m.name for m in domain_model_entities}
    endpoint_entities = entities_by_type.get("endpoint", [])
    enum_entities = entities_by_type.get("enum", [])
    readme_summary = _extract_product_summary_from_readme(repos, project)

    resilience_files: dict[str, list[str]] = defaultdict(list)
    integrations_found: set[str] = set()
    for e in entities:
        meta = e.metadata_json or {}
        for integ in meta.get("integrations", []):
            integrations_found.add(integ)
        for k, present in (meta.get("resilience_signals") or {}).items():
            if present:
                resilience_files[k].append(e.file_path)

    # --- LangGraph Nodes ---

    def analyze_repository(state: CurriculumState) -> CurriculumState:
        lang_counter: Counter[str] = Counter()
        framework_set: set[str] = set()
        total_files = sum(r.file_count for r in repos)
        total_lines = sum(r.line_count for r in repos)
        for r in repos:
            for k, v in (r.languages or {}).items():
                lang_counter[k] += v
            for fw in (r.frameworks or []):
                framework_set.add(fw)

        top_dirs: Counter[str] = Counter()
        for e in entities:
            if e.entity_type in ("module", "entrypoint", "config"):
                parts = e.file_path.split("/")
                top_dirs[parts[0] if len(parts) > 1 else "(root)"] += 1

        # Build verified domain entity catalog with REAL CRUD ownership (not imports!)
        def _pack_model(m: CodeEntity) -> dict[str, Any]:
            creators = sorted(
                {
                    f"{r.source_name} ({r.evidence_file})"
                    for r in incoming_rels.get(m.name, [])
                    if r.relationship_type == "creates_record" and r.evidence_file
                }
            )[:4]
            readers = sorted(
                {
                    f"{r.source_name} ({r.evidence_file})"
                    for r in incoming_rels.get(m.name, [])
                    if r.relationship_type == "reads_record" and r.evidence_file
                }
            )[:4]
            updaters = sorted(
                {
                    f"{r.source_name} ({r.evidence_file})"
                    for r in incoming_rels.get(m.name, [])
                    if r.relationship_type == "updates_record" and r.evidence_file
                }
            )[:4]
            return {
                "name": m.name,
                "file_path": m.file_path,
                "start_line": m.start_line,
                "end_line": m.end_line,
                "table_name": (m.metadata_json or {}).get("table_name"),
                "classification": (m.metadata_json or {}).get("classification", "domain_entity"),
                "fields": (m.metadata_json or {}).get("fields", [])[:12],
                "docstring": (m.docstring or "").strip()[:260],
                "created_by": creators,
                "read_by": readers,
                "updated_by": updaters,
            }

        raw_domain_models = [_pack_model(m) for m in domain_model_entities[:14]]
        resolved_er_edges = resolve_model_relationships(raw_domain_models, relationships)
        ordered_domain_models = _order_domain_chain(raw_domain_models, resolved_er_edges)

        operational_models = [_pack_model(m) for m in operational_model_entities[:8]]
        er_mermaid = build_er_diagram(ordered_domain_models, resolved_er_edges, max_entities=8)
        state_mermaid, state_caption = build_state_diagram(enum_entities)

        degree: Counter[str] = Counter()
        for rel in relationships:
            degree[rel.source_name] += 1
            degree[rel.target_name] += 1

        hot_symbols = sorted(
            [e for e in entities if e.entity_type in ("class", "function", "endpoint", "worker") and (e.metadata_json or {}).get("classification") not in ("infrastructure", "api_schema", "frontend_type")],
            key=lambda e: (degree[e.name] * 2 + e.complexity),
            reverse=True,
        )[:20]

        return {
            "repo_stats": {
                "repo_count": len(repos),
                "repo_names": [r.name for r in repos],
                "total_files": total_files,
                "total_lines": total_lines,
                "languages": dict(lang_counter.most_common(8)),
                "frameworks": sorted(framework_set),
                "integrations": sorted(integrations_found),
                "top_directories": [d for d, _ in top_dirs.most_common(12)],
                "entity_counts": {k: len(v) for k, v in entities_by_type.items()},
                "entrypoints": [e.file_path for e in entities_by_type.get("entrypoint", [])[:8]],
                "endpoints": [
                    {
                        "name": e.name,
                        "file": e.file_path,
                        "line": e.start_line,
                        "http_method": (e.metadata_json or {}).get("http_method"),
                        "route_path": (e.metadata_json or {}).get("route_path"),
                        "doc": (e.docstring or "").splitlines()[0] if e.docstring else "",
                    }
                    for e in endpoint_entities[:20]
                ],
                "domain_models": ordered_domain_models,
                "operational_models": operational_models,
                "er_edges": resolved_er_edges,
                "er_mermaid": er_mermaid,
                "state_mermaid": state_mermaid,
                "state_caption": state_caption,
                "enums": [
                    {"name": e.name, "file_path": e.file_path, "values": (e.metadata_json or {}).get("enum_values", [])}
                    for e in enum_entities[:8]
                ],
                "hot_symbols": [
                    {"name": e.name, "type": e.entity_type, "file": e.file_path, "line": e.start_line}
                    for e in hot_symbols
                ],
                "resilience_files": {k: sorted(set(v))[:6] for k, v in resilience_files.items()},
                "readme_summary": readme_summary,
            }
        }

    def synthesize_architecture(state: CurriculumState) -> CurriculumState:
        stats = state["repo_stats"]
        sys_model = state.get("system_model") or {}
        archetype = sys_model.get("system_archetype") or {}
        cross_rels = [r for r in relationships if r.relationship_type in ("repo_depends_on", "service_communicates")]
        arch_mermaid = sys_model.get("architecture_mermaid") or build_architecture_diagram(
            project.name,
            repos,
            stats["domain_models"],
            len(stats["endpoints"]),
            len(entities_by_type.get("worker", [])) + len(entities_by_type.get("event_consumer", [])),
            cross_rels,
            stats["integrations"],
            stats["top_directories"],
        )

        dom_names = [m["name"] for m in stats["domain_models"][:6]]
        sys_workflows = sys_model.get("workflows") or []
        wf_routes = [w["name"] for w in sys_workflows[:6]] or [
            f"{ep['http_method']} {ep['route_path']}" if ep.get("route_path") else ep["name"]
            for ep in stats["endpoints"][:6]
        ]
        sys_components = [
            {"name": c["name"], "responsibility": c["what_it_does"]}
            for c in (sys_model.get("components") or [])[:6]
        ]
        biz_ctx = sys_model.get("business_context") or {}

        arch_summary = {
            "purpose": biz_ctx.get("product_purpose")
            or stats.get("readme_summary")
            or f"{project.name} is a {archetype.get('display_label', 'software system').lower()} organized around {', '.join(c['name'] for c in sys_components[:4]) or 'its core modules'}.",
            "problem_solved": (
                "; ".join(biz_ctx.get("business_problems_solved", [])[:2])
                if biz_ctx.get("business_problems_solved")
                else archetype.get("summary") or f"Organizes {project.name} cleanly across {len(sys_components) or stats['repo_count']} major component(s)."
            ),
            "target_users": biz_ctx.get("target_users") or "Developers, end users, and connected services interacting with this system.",
            "architecture_style": sys_model.get("architecture_style") or archetype.get("display_label") or "Modular Application Architecture",
            "system_archetype": archetype,
            "execution_flow_summary": (
                f"Primary flows include {', '.join(wf_routes[:3])}."
                if wf_routes
                else f"Execution enters through {', '.join(stats['entrypoints'][:2]) or 'the primary module'} and coordinates across {', '.join(c['name'] for c in sys_components[:3]) or 'core components'}."
            ),
            "key_components": sys_components
            or [
                {"name": r.name, "responsibility": f"Repository owning {', '.join(r.frameworks[:3]) or r.primary_language or 'core logic'}."}
                for r in repos[:6]
            ],
            "languages": stats["languages"],
            "frameworks": stats["frameworks"],
            "integrations": stats["integrations"],
            "repo_count": stats["repo_count"],
            "total_files": stats["total_files"],
            "total_lines": stats["total_lines"],
            "business_entities": dom_names,
            "primary_workflows": wf_routes,
            "cross_repo_relationships": [
                {
                    "source": r.source_name,
                    "target": r.target_name,
                    "type": r.relationship_type,
                    "is_inferred": r.is_inferred,
                    "evidence": r.evidence_snippet,
                }
                for r in cross_rels[:20]
            ],
            "mermaid": arch_mermaid,
        }

        return {"architecture_summary": arch_summary, "architecture_mermaid": arch_mermaid}

    def extract_concepts(state: CurriculumState) -> CurriculumState:
        """Plan an archetype-adaptive, workflow-centric KT curriculum strictly from Stage A evidence."""
        stats = state["repo_stats"]
        sys_model = state.get("system_model") or {}
        archetype = sys_model.get("system_archetype") or {}
        aid = archetype.get("archetype_id", "modular_monolith")
        sys_components = sys_model.get("components") or []
        sys_workflows = sys_model.get("workflows") or []
        org_topo = sys_model.get("organization_topology") or {}
        dom_models = stats["domain_models"]
        entry_files = stats["entrypoints"][:4] or [e.file_path for e in entities[:3]]
        concepts: list[dict[str, Any]] = []

        # Level 1: Universal — System Purpose, Domain Context & Architecture Map
        concepts.append(
            {
                "slug": "system-context-and-architecture",
                "name": f"Understanding {project.name}: Purpose & {archetype.get('display_label', 'System')} Map",
                "category": "business_domain",
                "difficulty": "beginner",
                "level": 1,
                "chapter": "Level 1 — System Context & Architecture",
                "importance_score": 1.0,
                "summary": f"Build a clear mental model of what {project.name} does, why its architecture is shaped this way, and how its major components divide ownership.",
                "related_files": entry_files,
                "related_symbols": [c["name"] for c in sys_components[:4]] + [m["name"] for m in dom_models[:3]],
                "lesson_kind": "business_domain",
                "archetype_id": aid,
            }
        )

        # Level 2: Archetype-Adaptive Core Structural Layer
        if aid == "frontend_application":
            ui_pages = entities_by_type.get("ui_page", [])
            ui_hooks = entities_by_type.get("ui_hook", [])
            ui_comps = entities_by_type.get("ui_component", [])
            ui_files = list(dict.fromkeys([e.file_path for e in (ui_pages[:2] + ui_hooks[:2] + ui_comps[:2])])) or entry_files[:4]
            concepts.append(
                {
                    "slug": "frontend-component-and-state-architecture",
                    "name": "Pages, Reusable Components, Hooks & Client State Boundaries",
                    "category": "frontend_architecture",
                    "difficulty": "beginner",
                    "level": 2,
                    "chapter": "Level 2 — Frontend Architecture & State",
                    "importance_score": 0.96,
                    "summary": "Understand how routes/pages compose UI components, how custom hooks isolate data fetching and state, and how API boundaries stay decoupled from presentation.",
                    "related_files": ui_files,
                    "related_symbols": [e.name for e in (ui_pages[:3] + ui_hooks[:3])],
                    "lesson_kind": "frontend_architecture_story",
                    "archetype_id": aid,
                }
            )
        elif aid == "data_ml_platform":
            pipe_ents = entities_by_type.get("pipeline", []) + entities_by_type.get("ml_model", [])
            pipe_files = list(dict.fromkeys([e.file_path for e in pipe_ents[:5]])) or [
                f for c in sys_components[:3] for f in c["repository_mapping"]["key_files"][:2]
            ][:5]
            concepts.append(
                {
                    "slug": "data-pipeline-and-model-architecture",
                    "name": "Data Ingestion, Transformations, Feature & Model Architecture",
                    "category": "data_ml_architecture",
                    "difficulty": "beginner",
                    "level": 2,
                    "chapter": "Level 2 — Data & ML Architecture",
                    "importance_score": 0.96,
                    "summary": "Trace how raw data enters the platform, moves through staged transformations/DAGs, produces features or trained models, and maintains lineage.",
                    "related_files": pipe_files or entry_files,
                    "related_symbols": [e.name for e in pipe_ents[:6]],
                    "lesson_kind": "data_ml_architecture_story",
                    "archetype_id": aid,
                }
            )
        elif aid == "event_driven_system":
            ev_ents = entities_by_type.get("event_producer", []) + entities_by_type.get("event_consumer", []) + entities_by_type.get("worker", [])
            ev_files = list(dict.fromkeys([e.file_path for e in ev_ents[:5]])) or entry_files[:4]
            concepts.append(
                {
                    "slug": "event-topology-and-broker-contracts",
                    "name": "Producers, Message Brokers, Topics & Asynchronous Consumer Boundaries",
                    "category": "event_architecture",
                    "difficulty": "beginner",
                    "level": 2,
                    "chapter": "Level 2 — Event-Driven Topology",
                    "importance_score": 0.96,
                    "summary": "Understand which services publish domain events, how topics/queues decouple workloads, and how downstream consumers own side effects independently.",
                    "related_files": ev_files,
                    "related_symbols": [e.name for e in ev_ents[:6]],
                    "lesson_kind": "event_architecture_story",
                    "archetype_id": aid,
                }
            )
        elif aid in ("multi_repo_ecosystem", "microservices_ecosystem"):
            concepts.append(
                {
                    "slug": "service-ecosystem-and-boundaries",
                    "name": f"Service Boundaries, Shared Libraries & Contracts Across {project.name}",
                    "category": "distributed_architecture",
                    "difficulty": "beginner",
                    "level": 2,
                    "chapter": "Level 2 — Service Ecosystem & Boundaries",
                    "importance_score": 0.96,
                    "summary": f"Explore how {len(repos) if len(repos) > 1 else len(sys_components)} services/repositories divide ownership, share common packages, and manage upstream/downstream contracts.",
                    "related_files": entry_files[:4] or [f for c in sys_components[:3] for f in c["repository_mapping"]["key_files"][:1]],
                    "related_symbols": [r.name for r in repos[:6]] if len(repos) > 1 else [c["name"] for c in sys_components[:5]],
                    "lesson_kind": "service_ecosystem_story",
                    "archetype_id": aid,
                    "org_topology": org_topo,
                }
            )
        elif aid == "library_or_cli":
            core_files = [f for c in sys_components[:3] for f in c["repository_mapping"]["key_files"][:2]][:5] or entry_files
            concepts.append(
                {
                    "slug": "public-interface-and-core-internals",
                    "name": "Public Interface, Module Boundaries & Core Processing Internals",
                    "category": "library_architecture",
                    "difficulty": "beginner",
                    "level": 2,
                    "chapter": "Level 2 — Core Internals & Public API",
                    "importance_score": 0.95,
                    "summary": "Understand the public command/API surface exposed to users versus the internal abstractions and extension seams underneath.",
                    "related_files": core_files,
                    "related_symbols": [s["name"] for s in stats["hot_symbols"][:5]],
                    "lesson_kind": "library_internals_story",
                    "archetype_id": aid,
                }
            )

        # Include Progressive Domain Entity Lifecycle lesson whenever persistent domain models actually exist!
        if dom_models:
            chain_preview = " → ".join(m["name"] for m in dom_models[:4])
            concepts.append(
                {
                    "slug": "domain-entities-lifecycle",
                    "name": f"Data Lifecycle & Domain Entities: {chain_preview}",
                    "category": "data_architecture",
                    "difficulty": "beginner",
                    "level": 2,
                    "chapter": "Level 2 — Data Lifecycle & Persistence" if len(concepts) >= 2 else "Level 2 — System Architecture",
                    "importance_score": 0.95,
                    "summary": f"Walk progressively through a real scenario to see why {chain_preview} exist as distinct persistent entities, how they link, and who owns reads and writes.",
                    "related_files": list(dict.fromkeys([m["file_path"] for m in dom_models[:4]])),
                    "related_symbols": [m["name"] for m in dom_models[:6]],
                    "lesson_kind": "domain_story",
                    "archetype_id": aid,
                }
            )

        # Level 3: End-to-End Workflows (Multi-Modal: API, Event, Data/ML Pipeline, UI Journey, or CLI!)
        chapter_l3 = {
            "frontend_application": "Level 3 — Core User & Data-Fetching Flows",
            "data_ml_platform": "Level 3 — End-to-End Data & ML Pipelines",
            "event_driven_system": "Level 3 — End-to-End Event & Message Flows",
            "library_or_cli": "Level 3 — Core Execution & Command Flows",
        }.get(aid, "Level 3 — Core End-to-End Workflows")

        selected_workflows = sys_workflows[:2]
        for idx, wf in enumerate(selected_workflows):
            wf_files = list(dict.fromkeys([st["file_path"] for st in wf.get("stages", []) if st.get("file_path")]))
            wf_syms = list(dict.fromkeys([st["component"] for st in wf.get("stages", []) if st.get("component")]))
            trace_steps = [
                {
                    "step": st["stage"],
                    "actor": st["component"],
                    "file_path": st["file_path"],
                    "symbol": st["component"],
                    "line_range": f"L{st.get('line', 1)}",
                    "responsibility": st["action"],
                    "verified": True,
                }
                for st in wf.get("stages", [])
            ]
            concepts.append(
                {
                    "slug": _slugify(f"workflow-{idx + 1}-{wf['id']}"),
                    "name": f"Tracing a Real Flow: {wf['name']}",
                    "category": "core_workflow",
                    "difficulty": "intermediate",
                    "level": 3,
                    "chapter": chapter_l3,
                    "importance_score": 0.94 - idx * 0.03,
                    "summary": wf.get("business_scenario") or f"Follow `{wf['name']}` step-by-step across components, state changes, and boundaries.",
                    "related_files": wf_files or entry_files[:2],
                    "related_symbols": wf_syms[:6],
                    "lesson_kind": "workflow_walkthrough",
                    "trace_steps": trace_steps,
                    "sequence_mermaid": wf.get("sequence_mermaid"),
                    "anchor_symbol": wf_syms[0] if wf_syms else wf["name"],
                    "anchor_label": wf["name"],
                    "workflow_type": wf.get("workflow_type", "api"),
                    "archetype_id": aid,
                }
            )

        # Level 4: Tech Stack Decisions, Design Patterns & Integrations (only when evidenced)
        tech_list = sys_model.get("technology_intelligence") or []
        pattern_list = sys_model.get("design_patterns") or []
        if tech_list or pattern_list or stats["operational_models"]:
            p_files = list(
                dict.fromkeys(
                    [f for p in pattern_list[:3] for f in p.get("implementation_files", [])[:2]]
                    + [m["file_path"] for m in stats["operational_models"][:2]]
                )
            )[:5] or entry_files[:3]
            concepts.append(
                {
                    "slug": "tech-stack-and-design-patterns",
                    "name": "Technology Trade-Offs, Verified Design Patterns & External Boundaries",
                    "category": "deep_implementation",
                    "difficulty": "intermediate",
                    "level": 4,
                    "chapter": "Level 4 — Technology & Design Decisions",
                    "importance_score": 0.87,
                    "summary": "Understand why key technologies and architectural patterns were chosen here, where they live in code, and what trade-offs they introduce.",
                    "related_files": p_files,
                    "related_symbols": [p["pattern"] for p in pattern_list[:3]] + [t["technology"] for t in tech_list[:3]],
                    "lesson_kind": "tech_and_patterns_story",
                    "archetype_id": aid,
                    "tech_preview": tech_list[:4],
                    "patterns_preview": pattern_list[:4],
                }
            )

        # Level 5: Archetype-Specific Failure Scenarios & Architecture Review
        review_items = sys_model.get("architecture_review") or []
        ops_files = list(
            dict.fromkeys(
                [f for r in review_items[:3] for f in r.get("affected_components", [])[:2] if "/" in f or "." in f]
                + [fp for fps in stats["resilience_files"].values() for fp in fps[:2]]
            )
        )[:5] or entry_files[:3]
        concepts.append(
            {
                "slug": "failure-scenarios-and-arch-review",
                "name": (
                    "Client Resilience, API Failures & Frontend Review"
                    if aid == "frontend_application"
                    else (
                        "Pipeline Failures, Backfill Safety & Data Quality Gaps"
                        if aid == "data_ml_platform"
                        else (
                            "Broker Redeliveries, Poison Pills & Distributed Failure Modes"
                            if aid == "event_driven_system"
                            else "Operational Failures, Recovery Behavior & Architecture Review"
                        )
                    )
                ),
                "category": "operations",
                "difficulty": "advanced",
                "level": 5,
                "chapter": "Level 5 — Reliability & Architecture Review",
                "importance_score": 0.89,
                "summary": "Walk through concrete failure modes and observed architectural findings in this system, separating verified safeguards from missing gaps.",
                "related_files": ops_files,
                "related_symbols": [r["title"] for r in review_items[:3]] or [s["name"] for s in stats["hot_symbols"][:3]],
                "lesson_kind": "failure_story",
                "archetype_id": aid,
                "review_preview": review_items[:3],
            }
        )

        # Level 6: Archetype-Aware Debugging & Safe Change Impact
        change_files = list(
            dict.fromkeys(
                [m["file_path"] for m in dom_models[:2]]
                + [f for c in sys_components[:2] for f in c["repository_mapping"]["key_files"][:1]]
                + entry_files[:2]
            )
        )[:5]
        concepts.append(
            {
                "slug": "debugging-and-change-impact",
                "name": "Debugging Playbook & Making Your First Safe Change",
                "category": "developer_productivity",
                "difficulty": "advanced",
                "level": 6,
                "chapter": "Level 6 — Productivity & Change Impact",
                "importance_score": 0.9,
                "summary": f"Practice diagnosing real symptoms and tracing every layer affected when introducing a new requirement in {project.name}.",
                "related_files": change_files or entry_files[:3],
                "related_symbols": [c["name"] for c in sys_components[:3]],
                "lesson_kind": "change_impact_story",
                "archetype_id": aid,
            }
        )

        return {"concepts": concepts}

    def identify_prerequisites(state: CurriculumState) -> CurriculumState:
        by_level: dict[int, list[str]] = defaultdict(list)
        for c in state["concepts"]:
            by_level[c["level"]].append(c["slug"])
        prereqs: list[tuple[str, str]] = []
        prev: list[str] = []
        for lvl in range(1, 7):
            curr = by_level.get(lvl, [])
            if prev:
                for slug in curr:
                    prereqs.append((slug, prev[0]))
            if curr:
                prev = curr[:2]
        return {"prerequisites": prereqs}

    def _build_progressive_kt_steps(
        c: dict[str, Any],
        stats: dict[str, Any],
        arch: dict[str, Any],
        sys_model: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build a conversational, business-domain-first series of progressive KT beats (`kt_steps`)."""
        kind = c["lesson_kind"]
        dom_models = stats["domain_models"]
        er_edges = stats["er_edges"]
        endpoints = stats["endpoints"]
        res_files = stats["resilience_files"]
        dom_intel = (sys_model or {}).get("domain_intelligence") or {}
        dom_industry = dom_intel.get("industry") or {}
        dom_concepts = dom_intel.get("concepts") or []
        dom_by_key = {str(dc.get("term", "")).lower(): dc for dc in dom_concepts}
        for dc in dom_concepts:
            for ref in dc.get("implementation_references") or []:
                if ref.get("symbol"):
                    dom_by_key.setdefault(str(ref["symbol"]).lower(), dc)

        def _domain_intro_for(name: str) -> str:
            dc = dom_by_key.get(name.lower()) or dom_by_key.get(_humanize(name).lower())
            if not dc:
                return ""
            amb = f" *{dc['ambiguity_note']}*" if dc.get("ambiguity_note") else ""
            return (
                f"**In the real world ({dc.get('domain', 'this industry')}):** {dc['real_world_meaning']}{amb}\n\n"
                f"**Real-world example:** {dc['practical_example']}\n\n"
            )

        steps: list[dict[str, Any]] = []

        # Helper to attach compact expandable code references cleanly (max 2 per step, never repetitive)
        def _refs_for(pairs: list[tuple[str, str | None, str]]) -> list[dict[str, Any]]:
            out = []
            seen_lbl: set[str] = set()
            for fp, sym, why in pairs:
                ref = _make_compact_code_ref(db, project.id, fp, sym, why)
                if ref and ref["label"] not in seen_lbl:
                    seen_lbl.add(ref["label"])
                    out.append(ref)
            return out

        if kind == "business_domain":
            m_names = [m["name"] for m in dom_models[:4]]
            ep_names = [f"{e['http_method']} {e['route_path']}" if e.get("route_path") else e["name"] for e in endpoints[:4]]
            biz_ctx = (sys_model or {}).get("business_context") or {}
            purpose_text = (biz_ctx.get("product_purpose") or arch.get("purpose") or "").strip()
            industry_id = str(dom_industry.get("primary_domain_id") or "ambiguous")
            industry_name = dom_industry.get("primary_domain")
            industry_desc = str(dom_industry.get("domain_description") or "").strip()

            # Business-Context & Domain Validation Gate BEFORE rendering Lesson 1:
            # Never inject geopolitical/off-domain essays or misclassified AI-platform summaries for a business-vertical product!
            invalid_industry_markers = ("chinese government", "five-year plan", "national agenda", "artificial intelligence act")
            domain_is_valid = (
                bool(industry_name)
                and industry_id not in ("ambiguous", "ai_dev_platform")
                and bool(industry_desc)
                and not any(bad in industry_desc.lower() for bad in invalid_industry_markers)
            )
            industry_note = (
                f"**Industry Context — {industry_name}:** {industry_desc}\n\n"
                if domain_is_valid
                else ""
            )

            # Deployment-boundary-aware summary for Step 1 (explicitly separates deployed services vs in-process modules!)
            scg = ((sys_model or {}).get("service_map") or {}).get("service_communication_graph") or {}
            boundaries = scg.get("deployment_boundaries") or {}
            boundary_lines: list[str] = []
            if boundaries.get("deployed_services"):
                boundary_lines.append(f"- **Independently Deployed Services:** {', '.join(boundaries['deployed_services'])}")
            if boundaries.get("background_workers"):
                boundary_lines.append(f"- **Background Workers:** {', '.join(boundaries['background_workers'])}")
            if boundaries.get("application_modules"):
                boundary_lines.append(f"- **Application Modules (in-process):** {', '.join(boundaries['application_modules'][:8])}")
            if boundaries.get("internal_components"):
                boundary_lines.append(f"- **Internal Components:** {', '.join(boundaries['internal_components'][:6])}")
            if boundaries.get("infrastructure_services"):
                boundary_lines.append(f"- **Infrastructure Services:** {', '.join(boundaries['infrastructure_services'][:8])}")
            if boundaries.get("external_systems"):
                boundary_lines.append(f"- **External Systems:** {', '.join(boundaries['external_systems'][:6])}")
            boundary_overview = (
                "\n".join(boundary_lines)
                if boundary_lines
                else "\n".join(f"- **{s['name']}** — {s['role']}" for s in arch.get("subsystems", [])[:5])
            )

            steps = [
                {
                    "step_index": 0,
                    "step_type": "scenario",
                    "title": f"Welcome to {project.name}: Industry Context & System Map",
                    "narrative": (
                        f"Before we open a single file, let's understand both the **real-world business domain** and the architecture of **{project.name}**.\n\n"
                        f"{industry_note}"
                        f"{purpose_text}\n\n"
                        + (
                            f"We will introduce each domain term progressively as it becomes relevant—starting with core concepts like **{', '.join(m_names)}** "
                            f"and workflows such as **{', '.join(ep_names[:3])}**."
                            if m_names or ep_names
                            else "Let's look at how the major pieces of the application divide responsibility."
                        )
                    ),
                    "diagram": {
                        "kind": "flowchart",
                        "mermaid": state["architecture_mermaid"] if "architecture_mermaid" in locals() else arch.get("mermaid", ""),
                        "caption": f"High-level system map of {project.name} showing how external callers, deployed services, and persistent data connect.",
                    },
                    "code_refs": _refs_for([(fp, None, "Main entry point wiring the application together.") for fp in stats["entrypoints"][:1]]),
                    "checkpoint": None,
                },
                {
                    "step_index": 1,
                    "step_type": "concept",
                    "title": "How Deployment Boundaries & Modules Divide Responsibility",
                    "narrative": (
                        "When you join an unfamiliar codebase, distinguish **what is deployed separately** from **internal code modules inside one process**:\n\n"
                        f"{boundary_overview}\n\n"
                        "Knowing this boundary immediately tells you where a network hop happens versus an in-process function call."
                    ),
                    "diagram": None,
                    "code_refs": [],
                    "checkpoint": {
                        "prompt": (
                            f"Suppose a teammate tells you: 'Users are triggering {ep_names[0] if ep_names else 'a core workflow'}, and we need to change a business rule.' "
                            "Before editing any code, which layer of the system should you look at first, and why shouldn't business logic live directly inside database setup or UI types?"
                        ),
                        "interaction_type": "identify_owner",
                        "options": [],
                        "expected_reasoning": "Start at the API/entry handler to see which business service owns the rule, keeping domain logic out of infrastructure and frontend presentation layers.",
                        "hint": "Think about the separation between receiving a request, enforcing business rules, and storing data.",
                        "correct_explanation": "Starting at the entry point lets you trace straight into the service layer that owns business rules, while keeping database infrastructure and UI types cleanly decoupled.",
                    },
                },
                {
                    "step_index": 2,
                    "step_type": "recap",
                    "title": "Mental Model Checkpoint",
                    "narrative": (
                        f"You now have the bird's-eye view of **{project.name}**: what it does for users, how its major components divide ownership, "
                        "and where workflows enter the system.\n\n"
                        "Next, we'll walk through a concrete business scenario to see how the core domain entities relate and change over time."
                    ),
                    "diagram": None,
                    "code_refs": [],
                    "checkpoint": None,
                },
            ]

        elif kind == "domain_story" and dom_models:
            # PROGRESSIVE STORYTELLING across the real parent -> child FK chain (Section 2 & Section 17!)
            # NEVER dump an 8-entity bullet list at once! Introduce 1–2 entities per beat as they naturally arise.
            root_m = dom_models[0]
            second_m = dom_models[1] if len(dom_models) > 1 else None
            mid_models = dom_models[2:4]
            tail_models = dom_models[4:7]

            def _ownership_sentence(m: dict[str, Any]) -> str:
                parts = []
                if m["created_by"]:
                    parts.append(f"created by `{m['created_by'][0]}`")
                if m["updated_by"]:
                    parts.append(f"updated by `{m['updated_by'][0]}`")
                if parts:
                    return f"In the current codebase, `{m['name']}` records are " + " and ".join(parts) + "."
                return f"Static AST analysis shows `{m['name']}` is defined as a persistent entity; trace its callers in the service layer to confirm every write path."

            # Beat 0: Business Scenario + Root Entity vs Second Entity
            if second_m:
                edge_01 = next((e for e in er_edges if e["parent"] == root_m["name"] and e["child"] == second_m["name"]), None)
                rel_note = (
                    f"In our schema, one `{root_m['name']}` can have many `{second_m['name']}` records"
                    + (" *(inferred from field naming)*" if (edge_01 and edge_01["is_inferred"]) else "")
                    + "."
                    if edge_01
                    else f"`{root_m['name']}` and `{second_m['name']}` capture distinct parts of the lifecycle."
                )
                root_dom_intro = _domain_intro_for(root_m["name"])
                sec_dom_intro = _domain_intro_for(second_m["name"])
                beat0_narrative = (
                    f"Let's understand the **real-world business concepts first**, then see how **{project.name}** models them—introducing one concept at a time.\n\n"
                    f"### 1. Start with `{root_m['name']}`\n\n"
                    + (root_dom_intro or (f"{root_m['docstring']}\n\n" if root_m.get("docstring") else f"It represents the durable core `{_humanize(root_m['name'])}` concept in the business domain.\n\n"))
                    + f"### 2. Now connect `{second_m['name']}`\n\n"
                    + (sec_dom_intro or "")
                    + f"Imagine the same `{root_m['name']}` participates in this business process **more than once** over time. "
                    f"Why doesn't the software just overwrite the `{root_m['name']}` record every time?\n\n"
                    f"Because **`{root_m['name']}`** holds the durable identity, while each **`{second_m['name']}`** captures one discrete event or transaction. "
                    f"{rel_note} {_ownership_sentence(second_m)}"
                )
                beat0_checkpoint = {
                    "prompt": (
                        f"Imagine an existing `{root_m['name']}` already interacted with {project.name} yesterday, and today the same workflow runs for them again. "
                        f"Should the system create a brand-new `{root_m['name']}` record, or reuse the existing `{root_m['name']}` and create a new `{second_m['name']}`? Why?"
                    ),
                    "interaction_type": "understand_relationship",
                    "options": [],
                    "expected_reasoning": f"Reuse the existing {root_m['name']} record so identity and history stay unified, and create a new {second_m['name']} linked to that {root_m['name']} for the new interaction.",
                    "hint": f"Think about what happens to history and preferences if you duplicate `{root_m['name']}` every time a new `{second_m['name']}` happens.",
                    "correct_explanation": f"Reusing `{root_m['name']}` preserves a single source of truth for identity and history, while each `{second_m['name']}` cleanly tracks one individual interaction.",
                }
                beat0_refs = _refs_for([
                    (root_m["file_path"], root_m["name"], f"Defines persistent identity for `{root_m['name']}`."),
                    (second_m["file_path"], second_m["name"], f"Tracks each individual `{second_m['name']}` linked back to `{root_m['name']}`."),
                ])
            else:
                beat0_narrative = (
                    f"Let's start with the core business entity in **{project.name}**: **`{root_m['name']}`**.\n\n"
                    + (f"{root_m['docstring']}\n\n" if root_m.get("docstring") else f"It captures the primary business record the system manages.\n\n")
                    + _ownership_sentence(root_m)
                )
                beat0_checkpoint = {
                    "prompt": f"In your own words, what real-world business fact does `{root_m['name']}` represent in {project.name}, and what breaks if records are duplicated inconsistently?",
                    "interaction_type": "understand_relationship",
                    "options": [],
                    "expected_reasoning": f"{root_m['name']} acts as the persistent source of truth for this business concept; duplicates split history and corrupt downstream workflows.",
                    "hint": "Think about what downstream services expect when they query this record.",
                    "correct_explanation": f"Treating `{root_m['name']}` as a clean, well-owned source of truth keeps workflows and reporting consistent.",
                }
                beat0_refs = _refs_for([(root_m["file_path"], root_m["name"], f"Core persistent entity `{root_m['name']}`.")])

            steps.append(
                {
                    "step_index": 0,
                    "step_type": "scenario",
                    "title": f"Start With the Business Story: {root_m['name']}" + (f" & {second_m['name']}" if second_m else ""),
                    "narrative": beat0_narrative,
                    "diagram": None,
                    "code_refs": beat0_refs,
                    "checkpoint": beat0_checkpoint,
                }
            )

            # Beat 1: Progressive reveal of intermediate workflow entities + Verified ER Diagram!
            next_entities = mid_models + tail_models
            if next_entities:
                story_paras = [
                    "Once that initial interaction is underway, the system doesn't cram everything into one giant table. Watch how each follow-on entity earns its keep as the workflow progresses:"
                ]
                for em in next_entities[:4]:
                    parent_edge = next((e for e in er_edges if e["child"] == em["name"]), None)
                    link_phrase = (
                        f"It links back to **`{parent_edge['parent']}`**"
                        + (" *(inferred)*" if parent_edge["is_inferred"] else "")
                        + " so you can always trace which parent flow produced it."
                        if parent_edge
                        else "It isolates its own lifecycle state cleanly from neighboring records."
                    )
                    doc_part = f" {em['docstring']}" if em.get("docstring") else ""
                    em_human = _humanize(em["name"]).lower()
                    story_paras.append(
                        f"**`{em['name']}`** —{doc_part or f' Captures the {em_human} stage of the workflow.'} {link_phrase} {_ownership_sentence(em)}"
                    )
                beat1_narrative = "\n\n".join(story_paras)
                beat1_refs = _refs_for([(em["file_path"], em["name"], f"Defines `{em['name']}` and its foreign-key relationships.") for em in next_entities[:2]])
            else:
                beat1_narrative = (
                    "Here is the verified entity relationship map showing how persistent business records connect across the database. "
                    "Notice that infrastructure abstractions (like ORM `Base` classes) and frontend TypeScript interfaces are intentionally excluded—this diagram shows only true persistent business entities."
                )
                beat1_refs = []

            steps.append(
                {
                    "step_index": len(steps),
                    "step_type": "diagram",
                    "title": "Seeing the Full Entity Relationship Map",
                    "narrative": beat1_narrative,
                    "diagram": {
                        "kind": "erDiagram",
                        "mermaid": stats["er_mermaid"],
                        "caption": f"Verified persistent domain entities and foreign-key relationships in {project.name}.",
                    }
                    if stats.get("er_mermaid")
                    else None,
                    "code_refs": beat1_refs,
                    "checkpoint": {
                        "prompt": (
                            f"Looking at the entity map: why is separating `{next_entities[0]['name']}` from `{second_m['name'] if second_m else root_m['name']}` "
                            "better than storing everything as JSON blobs inside a single table?"
                            if next_entities
                            else f"If `{root_m['name']}` gains a new status or relationship, how does keeping entity responsibilities clear help the team?"
                        ),
                        "interaction_type": "understand_relationship",
                        "options": [],
                        "expected_reasoning": "Separating entities lets each stage maintain its own status, timestamps, retry/delivery lifecycle, and queryable history without bloating or locking the parent record.",
                        "hint": "Think about independent lifecycles, status tracking, retries, and querying history.",
                        "correct_explanation": "Each entity owns one clean lifecycle—so status updates, retries, or downstream outcomes don't tangle together inside one overloaded row.",
                    },
                }
            )

            # Beat 2: State Lifecycle Diagram (if real Enum states exist!) + Failure Scenario
            target_entity = second_m or root_m
            fail_narrative = (
                f"Now let's test this mental model against a real production hiccup.\n\n"
                f"Imagine the application successfully creates a **`{target_entity['name']}`** record, "
                "but the next step—calling an external provider or writing a downstream record—fails.\n\n"
                + (
                    f"- Look at the lifecycle states below to see how `{target_entity['name']}` transitions cleanly into a failure/terminal state instead of staying stuck in progress.\n"
                    if stats.get("state_mermaid")
                    else "- Check whether the service updates the record's status to a failed state or rolls back the transaction.\n"
                )
                + (
                    f"- **Observed transaction handling:** Commit/rollback logic exists in `{res_files['has_transactions'][0]}`."
                    if res_files.get("has_transactions")
                    else "- **Gap to verify:** No explicit rollback block was detected around these writes—verify whether partial records can be left behind."
                )
            )
            steps.append(
                {
                    "step_index": len(steps),
                    "step_type": "failure",
                    "title": f"Lifecycle & Failure Check: What If `{target_entity['name']}` Fails Mid-Flow?",
                    "narrative": fail_narrative,
                    "diagram": {
                        "kind": "stateDiagram-v2",
                        "mermaid": stats["state_mermaid"],
                        "caption": stats["state_caption"],
                    }
                    if stats.get("state_mermaid")
                    else None,
                    "code_refs": [],
                    "checkpoint": None,
                }
            )

            # Beat 3: Practical KT Exercise
            steps.append(
                {
                    "step_index": len(steps),
                    "step_type": "exercise",
                    "title": f"Hands-On KT Exercise: Trace a Change to `{target_entity['name']}`",
                    "narrative": (
                        f"Suppose Product asks to add a new `source_channel` attribute to every **`{target_entity['name']}`** so analytics can see where it originated.\n\n"
                        "Take two minutes to think through:\n"
                        f"1. Which persistent model file defines `{target_entity['name']}`?\n"
                        "2. Which API schemas and creation services must accept and persist the new field?\n"
                        "3. What should happen for historical rows already in the database before this release?"
                    ),
                    "diagram": None,
                    "code_refs": _refs_for([(target_entity["file_path"], target_entity["name"], f"Inspect `{target_entity['name']}` fields before planning the migration.")]),
                    "checkpoint": None,
                }
            )

        elif kind == "workflow_walkthrough":
            anchor_lbl = c.get("anchor_label") or c["name"]
            trace_steps = c.get("trace_steps", [])
            seq_mmd = c.get("sequence_mermaid")
            step_prose = "\n".join(
                f"{st['step']}. **`{st['actor']}`** — {st['responsibility']}"
                for st in trace_steps
            )
            first_f = c["related_files"][0] if c["related_files"] else None
            first_s = c["related_symbols"][0] if c["related_symbols"] else None
            second_f = c["related_files"][1] if len(c["related_files"]) > 1 else None
            second_s = c["related_symbols"][1] if len(c["related_symbols"]) > 1 else None

            # Just-in-time domain context ONLY for concepts actually touched by THIS workflow
            wf_domain_notes: list[str] = []
            wf_blob_low = f"{anchor_lbl} {' '.join(st['actor'] for st in trace_steps)}".lower()
            for dc in dom_concepts:
                if len(wf_domain_notes) >= 2:
                    break
                if dc["term"].lower() in wf_blob_low or any(
                    str(r.get("symbol", "")).lower() in wf_blob_low for r in dc.get("implementation_references", [])
                ):
                    wf_domain_notes.append(f"- **{dc['term']}** ({dc['domain']}): {dc['real_world_meaning']}")
            wf_domain_prefix = (
                "**Before tracing the code — Real-World Business Concepts Used Here:**\n"
                + "\n".join(wf_domain_notes)
                + "\n\n"
                if wf_domain_notes
                else ""
            )

            steps = [
                {
                    "step_index": 0,
                    "step_type": "scenario",
                    "title": f"Business Scenario: Triggering `{anchor_lbl}`",
                    "narrative": (
                        f"{wf_domain_prefix}"
                        f"Now let's follow what happens inside **{project.name}** the moment **`{anchor_lbl}`** is triggered.\n\n"
                        "Instead of reading files alphabetically, we're going to follow the exact baton pass from entry to completion:\n\n"
                        f"{step_prose or 'Let us inspect the handler and trace its collaborators.'}"
                    ),
                    "diagram": {
                        "kind": "sequenceDiagram",
                        "mermaid": seq_mmd,
                        "caption": f"Verified execution sequence for `{anchor_lbl}` derived from AST calls and database operations.",
                    }
                    if seq_mmd
                    else None,
                    "code_refs": _refs_for([(first_f, first_s, f"Entry handler orchestrating `{anchor_lbl}`.")] if first_f else []),
                    "checkpoint": {
                        "prompt": (
                            f"Looking at the sequence for `{anchor_lbl}`: if `{trace_steps[1]['actor'] if len(trace_steps) > 1 else anchor_lbl}` "
                            "throws an error halfway through, what happens to the caller and any data already written?"
                        ),
                        "interaction_type": "predict_failure",
                        "options": [],
                        "expected_reasoning": "The error propagates back to the entry handler unless caught; any earlier uncommitted DB writes should roll back, while already-committed writes or external calls need explicit recovery/status updates.",
                        "hint": "Check whether the failure happens before or after a database commit or external API call.",
                        "correct_explanation": "Tracing where DB commits and external side effects sit relative to failures tells you immediately whether partial state or retry bugs can happen.",
                    },
                },
                {
                    "step_index": 1,
                    "step_type": "walkthrough",
                    "title": "Purposeful Code Walkthrough: Responsibilities & Handoffs",
                    "narrative": (
                        f"Open the compact code reference below to see how **`{first_s or anchor_lbl}`** receives inputs, validates preconditions, "
                        + (f"and delegates domain work to **`{second_s}`**." if second_s else "and produces its final outcome.")
                        + "\n\nAs you read, focus on **three questions**: What triggers this component? What state does it read or mutate? What does the next stage expect?"
                    ),
                    "diagram": None,
                    "code_refs": _refs_for(
                        ([(first_f, first_s, "Receives the incoming trigger and coordinates validation.")] if first_f else [])
                        + ([(second_f, second_s, "Executes core business logic / persistence step.")] if second_f else [])
                    ),
                    "checkpoint": None,
                },
                {
                    "step_index": 2,
                    "step_type": "exercise",
                    "title": f"Debugging Scenario: `{anchor_lbl}` Returns Wrong Data",
                    "narrative": (
                        f"Imagine an engineer on call reports that **`{anchor_lbl}`** returned HTTP 200, yet the downstream record wasn't updated as expected.\n\n"
                        "Walk through the sequence diagram backwards: check the final persistence step first, then verify the business rule condition in the service layer, and finally confirm the incoming request payload."
                    ),
                    "diagram": None,
                    "code_refs": [],
                    "checkpoint": {
                        "prompt": f"Which component in `{anchor_lbl}` would you inspect first to narrow down whether the bug is bad input vs. faulty business logic vs. a missed DB update?",
                        "interaction_type": "debug_workflow",
                        "options": [],
                        "expected_reasoning": f"Inspect the entry boundary ({first_f or anchor_lbl}) to verify input validation, then trace the service/persistence step ({second_f or 'core handler'}) to verify state updates and commits.",
                        "hint": "Split the workflow in half—verify inputs entering the handler vs. state persisted at the end.",
                        "correct_explanation": "Checking boundary inputs and persisted state lets you isolate whether the issue is validation, domain logic, or persistence in minutes.",
                    },
                },
            ]

        elif kind == "failure_story":
            primary_m = dom_models[0]["name"] if dom_models else "core record"
            observed_safeguards = []
            missing_gaps = []
            for key, ok_txt, gap_txt in [
                ("has_exception_handling", "Structured exception handling", "No explicit exception handlers observed"),
                ("has_retries", "Retry / backoff logic", "No retry or backoff logic observed for transient external outages"),
                ("has_timeouts", "Explicit network/call timeouts", "No explicit timeouts detected on downstream calls"),
                ("has_transactions", "Transaction commit/rollback blocks", "No explicit rollback/atomic wrappers detected"),
                ("has_idempotency", "Idempotency / deduplication safeguards", "No idempotency guards detected for duplicate requests or webhook replays"),
            ]:
                if res_files.get(key):
                    observed_safeguards.append(f"- **Verified in code:** {ok_txt} (`{res_files[key][0]}`)")
                else:
                    missing_gaps.append(f"- **Missing / Unverified gap:** {gap_txt}")

            steps = [
                {
                    "step_index": 0,
                    "step_type": "failure",
                    "title": f"Concrete Failure Scenario: External Dependency Fails Mid-{primary_m}",
                    "narrative": (
                        f"Let's walk through what happens in **{project.name}** on a bad day in production.\n\n"
                        f"Imagine the system successfully persists a **`{primary_m}`**, and on the very next step an external provider rejects the request, times out, or delivers the same webhook twice.\n\n"
                        "Here is what our static analysis actually observed in this repository:\n\n"
                        + ("\n".join(observed_safeguards) if observed_safeguards else "- Very few explicit recovery mechanisms were detected in source files.")
                        + "\n\n**Gaps to be aware of before shipping changes:**\n"
                        + ("\n".join(missing_gaps) if missing_gaps else "- Core safeguards are present; verify edge-case coverage in tests.")
                    ),
                    "diagram": {
                        "kind": "stateDiagram-v2",
                        "mermaid": stats["state_mermaid"],
                        "caption": stats["state_caption"],
                    }
                    if stats.get("state_mermaid")
                    else None,
                    "code_refs": _refs_for([(c["related_files"][0], None, "Representative error-handling and operational boundary.")] if c["related_files"] else []),
                    "checkpoint": {
                        "prompt": (
                            f"Suppose an external webhook or client retries the exact same request twice after a network timeout. "
                            f"Based on what we found above, could {project.name} accidentally create duplicate `{primary_m}` records or trigger duplicate side effects? How would you guard against it?"
                        ),
                        "interaction_type": "predict_failure",
                        "options": [],
                        "expected_reasoning": "Without an idempotency key or unique constraint/deduplication check, retries can create duplicate records or repeat external calls; guarding with a unique key or processed-event table prevents double execution.",
                        "hint": "Think about idempotency keys, unique database constraints, or an inbox/processed-event check.",
                        "correct_explanation": "Idempotency keys and unique constraints ensure that safely retrying a timed-out request never produces duplicate business effects.",
                    },
                },
                {
                    "step_index": 1,
                    "step_type": "recap",
                    "title": "Operational Readiness Takeaways",
                    "narrative": (
                        "Always separate **verified recovery behavior** in the codebase from **assumed behavior**. "
                        "Whenever you add a new external call or background job, explicitly ask: *What is the timeout? Is it retryable? Is it idempotent? What state is the record left in if it fails?*"
                    ),
                    "diagram": None,
                    "code_refs": [],
                    "checkpoint": None,
                },
            ]

        elif kind == "change_impact_story":
            aid = c.get("archetype_id", "modular_monolith")
            primary_m = dom_models[0] if dom_models else None
            primary_ep = endpoints[0] if endpoints else None
            first_rel_file = c["related_files"][0] if c.get("related_files") else project.name
            if aid == "frontend_application":
                steps = [
                    {
                        "step_index": 0,
                        "step_type": "scenario",
                        "title": "Real Frontend Engineering Task: Extending a UI Workflow Safely",
                        "narrative": (
                            f"Suppose your team needs to add a new filter or interactive capability to **{project.name}**.\n\n"
                            "Before modifying JSX, trace the four client boundaries:\n"
                            "1. **API / Data Contract Layer** — update typed client requests and response interfaces first.\n"
                            "2. **Hooks & State Layer** — decide whether this state belongs in URL params, server cache, or local component state.\n"
                            f"3. **Page & Component Layer** (`{first_rel_file}`) — compose clean presentational components with loading/error states.\n"
                            "4. **Regression & Type Safety** — run static type checks and UI tests to confirm no sibling routes broke."
                        ),
                        "diagram": None,
                        "code_refs": _refs_for([(first_rel_file, None, "Primary frontend entry/component boundary.")]),
                        "checkpoint": {
                            "prompt": "Why should API response parsing and server-state fetching live inside dedicated client/hook modules rather than directly inside visual UI components?",
                            "interaction_type": "change_impact",
                            "options": [],
                            "expected_reasoning": "Separating API clients and data hooks from presentation components prevents duplicated fetch logic, keeps types consistent across screens, and makes components reusable and testable.",
                            "hint": "Think about what happens when a backend field changes and five screens consume it.",
                            "correct_explanation": "Centralizing API/hook boundaries limits contract changes to one layer instead of scattering fragile fetch logic across visual components.",
                        },
                    },
                ]
            elif aid == "data_ml_platform":
                steps = [
                    {
                        "step_index": 0,
                        "step_type": "scenario",
                        "title": "Real Data/ML Task: Introducing a New Upstream Feature or Transformation",
                        "narrative": (
                            f"Suppose stakeholders request a new analytical metric or model feature inside **{project.name}**.\n\n"
                            "Trace the lineage before modifying pipeline code:\n"
                            f"1. **Source & Ingestion Contract** (`{first_rel_file}`) — confirm source freshness, nullability, and schema compatibility.\n"
                            "2. **Transformation / Feature Stage** — implement deterministic, idempotent calculations so backfills reproduce identical results.\n"
                            "3. **Downstream Consumers & Models** — check which downstream tables, dashboards, or inference pipelines depend on this schema.\n"
                            "4. **Validation & Backfill Strategy** — add data-quality assertions and plan safe partition backfills."
                        ),
                        "diagram": None,
                        "code_refs": _refs_for([(first_rel_file, None, "Core data/ML pipeline stage.")]),
                        "checkpoint": {
                            "prompt": "If an upstream data source changes a column's type or meaning without updating downstream validation, what breaks across the pipeline and how do you guard against it?",
                            "interaction_type": "change_impact",
                            "options": [],
                            "expected_reasoning": "Silent schema drift can break downstream transformations or degrade ML model predictions (training-serving skew); schema validation checks at stage boundaries catch drift early.",
                            "hint": "Think about both hard runtime crashes and silent metric/model quality degradation.",
                            "correct_explanation": "Explicit schema contracts and data-quality assertions stop upstream drift from silently corrupting downstream datasets or model inference.",
                        },
                    },
                ]
            elif aid == "event_driven_system":
                steps = [
                    {
                        "step_index": 0,
                        "step_type": "scenario",
                        "title": "Real Distributed Systems Task: Evolving an Event Contract Safely",
                        "narrative": (
                            f"Suppose a new business requirement adds a field to a core event published in **{project.name}**.\n\n"
                            "In an event-driven architecture, producers and consumers deploy independently:\n"
                            f"1. **Event Contract** (`{first_rel_file}`) — make additive, backward-compatible schema changes (never rename/remove required fields in one step).\n"
                            "2. **Consumers First** — deploy consumers that tolerate both old and new event shapes before upgrading producers.\n"
                            "3. **Idempotency & DLQ Check** — confirm in-flight messages already sitting in broker topics won't poison upgraded consumers.\n"
                            "4. **Observability** — trace correlation IDs across producer and consumer logs."
                        ),
                        "diagram": None,
                        "code_refs": _refs_for([(first_rel_file, None, "Event producer/consumer boundary.")]),
                        "checkpoint": {
                            "prompt": "Why is renaming a required event field in a single deployment dangerous in an event-driven system?",
                            "interaction_type": "change_impact",
                            "options": [],
                            "expected_reasoning": "In-flight messages in the broker or rolling instances of producers/consumers still speak the old schema, causing deserialization failures and dead-letter spikes.",
                            "hint": "Think about messages already queued in the broker during a rolling deploy.",
                            "correct_explanation": "Expand-and-contract (additive optional fields first, consumer upgrade, then producer cutover) prevents rolling-deploy deserialization outages.",
                        },
                    },
                ]
            elif aid == "library_or_cli":
                steps = [
                    {
                        "step_index": 0,
                        "step_type": "scenario",
                        "title": "Real Library/CLI Task: Adding a New Flag or Public API Option",
                        "narrative": (
                            f"Suppose you need to extend **{project.name}** with a new public option or command.\n\n"
                            "Check four boundaries before editing:\n"
                            f"1. **Public Surface** (`{first_rel_file}`) — keep existing flags/signatures backward-compatible.\n"
                            "2. **Core Execution Engine** — keep internal processing pure and decoupled from CLI/IO formatting.\n"
                            "3. **Error Handling & Exit Codes** — surface actionable errors for invalid user inputs.\n"
                            "4. **Automated Tests & Docs** — lock expected behavior with unit tests before shipping."
                        ),
                        "diagram": None,
                        "code_refs": _refs_for([(first_rel_file, None, "Public command/API entry point.")]),
                        "checkpoint": {
                            "prompt": "Why should core processing logic stay separated from CLI argument parsing or terminal formatting?",
                            "interaction_type": "change_impact",
                            "options": [],
                            "expected_reasoning": "Decoupling core logic from CLI parsing lets you unit-test behavior directly, reuse it programmatically as a library, and change CLI flags without rewriting core internals.",
                            "hint": "Think about testability and programmatic reuse.",
                            "correct_explanation": "Keeping CLI parsing thin and delegating to pure internal modules maximizes testability and long-term maintainability.",
                        },
                    },
                ]
            else:
                m_name = primary_m["name"] if primary_m else "core domain entity"
                ep_lbl = (
                    f"{primary_ep['http_method']} {primary_ep['route_path']}"
                    if (primary_ep and primary_ep.get("route_path"))
                    else (primary_ep["name"] if primary_ep else "primary workflow")
                )
                m_file_hint = f"`{primary_m['file_path']}`" if primary_m else "model/data layer"
                ep_file_hint = f"`{primary_ep['file']}`" if primary_ep else "service layer"
                steps = [
                    {
                        "step_index": 0,
                        "step_type": "scenario",
                        "title": f"Real Engineering Task: Extending `{m_name}` & `{ep_lbl}` Safely",
                        "narrative": (
                            f"Suppose a new product requirement adds a tracked attribute to **`{m_name}`** and enforces a rule during **`{ep_lbl}`**.\n\n"
                            "Senior engineers trace the ripple across four layers before touching code:\n"
                            f"1. **Persistence & Migrations** ({m_file_hint}) — introduce schema changes safely for existing rows.\n"
                            "2. **Contracts & Validation Schemas** — expose the field backward-compatibly for active clients.\n"
                            f"3. **Domain Service Logic** ({ep_file_hint}) — enforce invariants and edge cases.\n"
                            "4. **Downstream Consumers & Tests** — update dependent services, UI types, and automated tests."
                        ),
                        "diagram": None,
                        "code_refs": _refs_for(
                            ([(primary_m["file_path"], primary_m["name"], f"Persistent definition of `{m_name}`.")] if primary_m else [])
                            + ([(primary_ep["file"], primary_ep["name"], f"Workflow handler `{ep_lbl}`.")] if primary_ep else [])
                        ),
                        "checkpoint": {
                            "prompt": (
                                f"If you add a required non-nullable field to `{m_name}` without a default value or phased migration, "
                                "what breaks in production during deployment?"
                            ),
                            "interaction_type": "change_impact",
                            "options": [],
                            "expected_reasoning": "Existing rows in storage will fail a NOT NULL migration, and older callers or in-flight requests that omit the new field will fail validation during rollout.",
                            "hint": "Think about both existing persisted records and zero-downtime compatibility with older callers.",
                            "correct_explanation": "Adding new fields as nullable or with a safe default first prevents migration failures and avoids breaking in-flight callers.",
                        },
                    },
                    {
                        "step_index": 1,
                        "step_type": "exercise",
                        "title": "Debugging Playbook: Symptom → First File to Open",
                        "narrative": (
                            f"Keep this quick mental map whenever you debug **{project.name}**:\n\n"
                            + (f"- **Unexpected response on `{ep_lbl}`:** Start in `{primary_ep['file']}` and trace downstream collaborators.\n" if primary_ep else "")
                            + (f"- **Missing or stale `{m_name}` state:** Inspect `{primary_m['file_path']}` and check who creates/updates it.\n" if primary_m else "")
                            + "- **Unclear PR or AI-generated branch changes:** Open **Learn My Changes** to trace every changed symbol and blast radius."
                        ),
                        "diagram": None,
                        "code_refs": [],
                        "checkpoint": None,
                    },
                ]

        elif kind in (
            "frontend_architecture_story",
            "data_ml_architecture_story",
            "event_architecture_story",
            "service_ecosystem_story",
            "library_internals_story",
            "tech_and_patterns_story",
        ):
            first_f = c["related_files"][0] if c.get("related_files") else None
            if kind == "frontend_architecture_story":
                ui_pages = [e.name for e in entities_by_type.get("ui_page", [])[:4]]
                ui_hooks = [e.name for e in entities_by_type.get("ui_hook", [])[:4]]
                narrative = (
                    f"In **{project.name}**, the frontend separates visual screens from stateful data-fetching logic.\n\n"
                    + (f"- **Route Pages / Views:** {', '.join(f'`{p}`' for p in ui_pages)}\n" if ui_pages else "")
                    + (f"- **Custom Hooks & State Boundaries:** {', '.join(f'`{h}`' for h in ui_hooks)}\n" if ui_hooks else "")
                    + "\nPages compose reusable UI components while delegating API calls and caching to hooks/stores—keeping presentation clean and testable."
                )
                cp_prompt = "Why does separating route pages, reusable visual components, and data-fetching hooks reduce regression risk when the UI evolves?"
                cp_expected = "Isolating data fetching/state in hooks lets visual components remain pure and reusable, while API contract changes only affect the hook/client layer."
            elif kind == "data_ml_architecture_story":
                pipes = [e.name for e in (entities_by_type.get("pipeline", []) + entities_by_type.get("ml_model", []))[:6]]
                narrative = (
                    f"**{project.name}** is structured as a staged data & ML processing platform rather than a request-response CRUD app.\n\n"
                    + (f"- **Observed Pipeline Stages / Models:** {', '.join(f'`{p}`' for p in pipes)}\n" if pipes else "")
                    + "\nEach stage consumes validated upstream datasets, performs deterministic transformations or training, and writes reproducible outputs for downstream stages."
                )
                cp_prompt = "Why do data and ML platforms split ingestion, transformation/feature engineering, and training/serving into distinct stages instead of one monolithic script?"
                cp_expected = "Staged pipelines make failures retryable per stage, enable safe backfills, preserve data lineage, and prevent training-serving skew."
            elif kind == "event_architecture_story":
                prods = [e.name for e in entities_by_type.get("event_producer", [])[:4]]
                cons = [e.name for e in (entities_by_type.get("event_consumer", []) + entities_by_type.get("worker", []))[:4]]
                narrative = (
                    f"**{project.name}** coordinates core work asynchronously through events and message consumers.\n\n"
                    + (f"- **Event Producers:** {', '.join(f'`{p}`' for p in prods)}\n" if prods else "")
                    + (f"- **Event Consumers / Workers:** {', '.join(f'`{x}`' for x in cons)}\n" if cons else "")
                    + "\nPublishing immutable domain events lets upstream producers finish quickly while downstream consumers process side effects independently."
                )
                cp_prompt = "What trade-off does this system accept by communicating over asynchronous message topics instead of direct synchronous HTTP calls?"
                cp_expected = "It gains loose coupling, resilience to downstream slowness, and independent scaling, in exchange for eventual consistency and needing idempotent consumers."
            elif kind == "service_ecosystem_story":
                org_topo = c.get("org_topology") or {}
                tiers = org_topo.get("tiers") or []
                shared = org_topo.get("shared_libraries") or []
                tier_lines = "\n".join(f"- **{t['tier']}** ({t['count']} repo(s)): {', '.join(r['name'] for r in t['repositories'][:4])}" for t in tiers[:5])
                narrative = (
                    f"**{project.name}** spans multiple collaborating services/repositories rather than a single codebase.\n\n"
                    + (f"{tier_lines}\n\n" if tier_lines else "")
                    + (f"**High-Impact Shared Packages:** {', '.join(f'`{s['name']}` (used by {s['fan_in']} repos)' for s in shared[:3])}\n\n" if shared else "")
                    + "Understanding upstream dependencies and downstream blast radius is the key to deploying changes safely without breaking sibling services."
                )
                cp_prompt = "Before changing an interface inside a shared library or core upstream service, what must you check across the ecosystem?"
                cp_expected = "Identify every downstream dependent service, ensure backward-compatible contract evolution, and coordinate contract tests before removing old fields."
            elif kind == "library_internals_story":
                syms = c.get("related_symbols", [])[:5]
                narrative = (
                    f"As a developer-facing tool or library, **{project.name}** draws a clear line between its **public surface** and its **internal implementation**.\n\n"
                    + (f"- **Key Entrypoints & Core Symbols:** {', '.join(f'`{s}`' for s in syms)}\n" if syms else "")
                    + "\nKeeping internal modules encapsulated lets maintainers optimize internals without breaking downstream callers."
                )
                cp_prompt = "Why is drawing a strict boundary between a library/CLI's public interface and its internal modules critical over time?"
                cp_expected = "A narrow, stable public API protects downstream users from breaking changes while giving maintainers freedom to refactor internal implementations."
            else:
                techs = c.get("tech_preview") or []
                pats = c.get("patterns_preview") or []
                t_lines = "\n".join(f"- **{t['technology']}** ({t['category']}) — {t['problem_solved']}" for t in techs[:4])
                p_lines = "\n".join(f"- **{p['pattern']}** — {p['plain_explanation']}" for p in pats[:4])
                narrative = (
                    f"Every technology and design pattern in **{project.name}** was adopted to solve a concrete engineering constraint:\n\n"
                    + (f"**Key Technologies Observed:**\n{t_lines}\n\n" if t_lines else "")
                    + (f"**Verified Design Patterns:**\n{p_lines}\n\n" if p_lines else "")
                    + "Understanding these trade-offs prevents accidental anti-patterns when extending the codebase."
                )
                cp_prompt = "When adding a new capability to this codebase, why should you follow the existing architectural patterns and boundaries rather than bypassing them with ad-hoc shortcuts?"
                cp_expected = "Following established boundaries keeps error handling, testing, and dependencies consistent and avoids hidden coupling across modules."

            steps = [
                {
                    "step_index": 0,
                    "step_type": "scenario",
                    "title": c["name"],
                    "narrative": narrative,
                    "diagram": None,
                    "code_refs": _refs_for([(first_f, None, f"Representative file for {c['name']}.")] if first_f else []),
                    "checkpoint": {
                        "prompt": cp_prompt,
                        "interaction_type": "explain",
                        "options": [],
                        "expected_reasoning": cp_expected,
                        "hint": "Focus on boundaries, blast radius, and long-term maintainability.",
                        "correct_explanation": cp_expected,
                    },
                },
                {
                    "step_index": 1,
                    "step_type": "recap",
                    "title": "Architecture Takeaways",
                    "narrative": f"You now understand how **{c['name']}** shapes day-to-day engineering work in **{project.name}**.",
                    "diagram": None,
                    "code_refs": [],
                    "checkpoint": None,
                },
            ]

        else:
            # Integrations / Multi-repo boundaries story
            op_names = [m["name"] for m in stats["operational_models"][:4]]
            integs = stats["integrations"][:5]
            steps = [
                {
                    "step_index": 0,
                    "step_type": "scenario",
                    "title": c["name"],
                    "narrative": (
                        f"Beyond core domain logic, **{project.name}** relies on clean boundaries for external services and background operations.\n\n"
                        + (f"- **External Integrations:** {', '.join(integs)}\n" if integs else "")
                        + (f"- **Operational / Supporting Tables (kept separate from business entities):** {', '.join(f'`{n}`' for n in op_names)}\n" if op_names else "")
                        + "\nKeeping integration adapters, background workers, and operational logs isolated ensures that swapping an external provider or retrying a failed webhook doesn't corrupt core business workflows."
                    ),
                    "diagram": None,
                    "code_refs": _refs_for([(c["related_files"][0], None, "Integration / operational boundary implementation.")] if c["related_files"] else []),
                    "checkpoint": {
                        "prompt": (
                            f"Why does {project.name} keep operational records (like audit/outbox/usage logs) or external provider adapters separated from core business entities?"
                        ),
                        "interaction_type": "explain",
                        "options": [],
                        "expected_reasoning": "Isolating operational logs and provider adapters keeps core domain models clean, makes provider swaps or retries safer, and prevents operational noise from coupling to business rules.",
                        "hint": "Think about what happens if you switch external providers or need to retry failed outbound events.",
                        "correct_explanation": "Separating integration adapters and operational tables protects core business models from vendor lock-in and delivery retries.",
                    },
                },
                {
                    "step_index": 1,
                    "step_type": "recap",
                    "title": "Boundary Takeaways",
                    "narrative": "Whenever an integration slows down or a background task stalls, you now know the exact boundary to inspect without untangling core business rules.",
                    "diagram": None,
                    "code_refs": [],
                    "checkpoint": None,
                },
            ]

        # Optionally let the live LLM (e.g. Groq openai/gpt-oss-120b) rewrite the step narratives & checkpoints
        # into an extraordinarily natural, domain-specific Senior-Engineer KT conversation!
        llm_steps = call_llm_json(
            system_prompt=(
                "You are a warm, experienced Senior Staff Engineer conducting an interactive 1-on-1 Knowledge Transfer (KT) session. "
                "CRITICAL RULES:\n"
                "1. Teach the SOFTWARE SYSTEM through a real business scenario—NEVER write a dry architecture report or entity catalogue!\n"
                "2. Assume the learner already knows the repository's programming languages and basic software engineering concepts. NEVER explain language syntax.\n"
                "3. Keep each step conversational, concise (2-4 short paragraphs), and crystal clear—avoid repeating file paths or boilerplate labels.\n"
                "4. Introduce entities/components progressively as the business story needs them.\n"
                "5. Keep the exact step count and preserve verified diagrams and code_refs—return JSON: "
                "{\"steps\": [{\"step_index\": 0, \"title\": \"...\", \"narrative\": \"...\", \"checkpoint\": {\"prompt\": \"...\", \"expected_reasoning\": \"...\", \"hint\": \"...\", \"correct_explanation\": \"...\"} or null}]}.\n"
                "6. Never invent entities, files, or behavior not grounded in the input. Explicitly label inferences when needed."
            ),
            user_prompt=(
                f"Project: {project.name}\nLesson: {c['name']}\nProduct Context: {arch.get('purpose', '')}\n"
                f"Verified Domain Entities: {[m['name'] for m in dom_models]}\n"
                f"Verified FK Relationships: {er_edges[:10]}\n"
                f"Draft Grounded Steps to Elevate into Natural Senior-Engineer KT:\n"
                + "\n---\n".join(
                    f"Step {s['step_index']} ({s['step_type']}): {s['title']}\n{s['narrative']}\nCheckpoint: {s['checkpoint']['prompt'] if s.get('checkpoint') else 'None'}"
                    for s in steps
                )
            ),
            workflow_name=f"kt_steps_{kind}",
            user=user,
            project_id=project.id,
            db=db,
            max_tokens=2200,
        )
        if llm_steps and isinstance(llm_steps.get("steps"), list):
            by_idx = {int(item.get("step_index", i)): item for i, item in enumerate(llm_steps["steps"]) if isinstance(item, dict)}
            for s in steps:
                upd = by_idx.get(s["step_index"])
                if upd:
                    if upd.get("title"):
                        s["title"] = str(upd["title"])[:160]
                    if upd.get("narrative") and len(str(upd["narrative"])) > 40:
                        s["narrative"] = str(upd["narrative"])
                    if s.get("checkpoint") and isinstance(upd.get("checkpoint"), dict) and upd["checkpoint"].get("prompt"):
                        s["checkpoint"]["prompt"] = str(upd["checkpoint"]["prompt"])
                        if upd["checkpoint"].get("expected_reasoning"):
                            s["checkpoint"]["expected_reasoning"] = str(upd["checkpoint"]["expected_reasoning"])
                        if upd["checkpoint"].get("hint"):
                            s["checkpoint"]["hint"] = str(upd["checkpoint"]["hint"])
                        if upd["checkpoint"].get("correct_explanation"):
                            s["checkpoint"]["correct_explanation"] = str(upd["checkpoint"]["correct_explanation"])

        return {
            "kt_steps": steps,
            "what_we_learn": c["summary"],
            "why_it_exists": steps[0]["narrative"][:450] if steps else c["summary"],
            "how_it_works_in_system": "\n\n".join(s["narrative"] for s in steps[:2]),
            "what_can_go_wrong": next((s["narrative"] for s in steps if s["step_type"] == "failure"), ""),
            "practical_exercise": next(
                (
                    {
                        "title": s["title"],
                        "scenario": s["narrative"],
                        "tasks": [s["narrative"]],
                        "target_files": [r["file_path"] for r in s.get("code_refs", [])],
                    }
                    for s in steps
                    if s["step_type"] == "exercise"
                ),
                None,
            ),
            "execution_trace": c.get("trace_steps", []),
            "sequence_diagram_mermaid": c.get("sequence_mermaid"),
            "recap": steps[-1]["narrative"] if steps else c["summary"],
            "summary": steps[-1]["narrative"] if steps else c["summary"],
        }

    def generate_curriculum(state: CurriculumState) -> CurriculumState:
        stats = state["repo_stats"]
        arch = state["architecture_summary"]
        concepts = state["concepts"]
        prereq_map: dict[str, list[str]] = defaultdict(list)
        for cid, pid in state["prerequisites"]:
            prereq_map[cid].append(pid)

        sys_model = state.get("system_model") or {}
        lessons_plan: list[dict[str, Any]] = []
        for idx, c in enumerate(concepts):
            content_json = _build_progressive_kt_steps(c, stats, arch, sys_model)
            # Attach architecture diagram onto Lesson 1 step 0 cleanly
            if c["lesson_kind"] == "business_domain" and content_json["kt_steps"]:
                content_json["kt_steps"][0]["diagram"] = {
                    "kind": "flowchart",
                    "mermaid": state["architecture_mermaid"],
                    "caption": f"How {project.name}'s major components collaborate.",
                }

            lessons_plan.append(
                {
                    "concept_slug": c["slug"],
                    "level": c["level"],
                    "chapter_title": c["chapter"],
                    "order_index": idx,
                    "title": c["name"],
                    "learning_objective": c["summary"],
                    "difficulty": c["difficulty"],
                    "estimated_minutes": 6 + len(content_json["kt_steps"]) * 3,
                    "prerequisites": prereq_map.get(c["slug"], []),
                    "relevant_files": c["related_files"],
                    "relevant_symbols": c["related_symbols"],
                    "content_json": content_json,
                    "knowledge_checks": [
                        {
                            "question": s["checkpoint"]["prompt"],
                            "hint": s["checkpoint"].get("hint", ""),
                            "expected_key_idea": s["checkpoint"].get("expected_reasoning", ""),
                        }
                        for s in content_json["kt_steps"]
                        if s.get("checkpoint")
                    ],
                    "completion_criteria": f"Work through all {len(content_json['kt_steps'])} interactive KT steps and checkpoints for {c['name']}.",
                }
            )

        # Project-Specific Domain Glossary powered by Stage A Domain Intelligence (Real-world meaning + code bridge!)
        glossary_items: list[dict[str, Any]] = []
        seen_slugs: set[str] = set()
        dom_concepts_all = (sys_model.get("domain_intelligence") or {}).get("concepts") or []
        default_concept_slug = concepts[0]["slug"] if concepts else "system-context-and-architecture"
        domain_lesson_slug = (
            "domain-entities-lifecycle"
            if any(x["slug"] == "domain-entities-lifecycle" for x in concepts)
            else default_concept_slug
        )

        for dc in dom_concepts_all[:14]:
            slug = _slugify(dc["slug"])
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            glossary_items.append(
                {
                    "concept_slug": domain_lesson_slug,
                    "term": dc["term"],
                    "slug": slug,
                    "category": dc.get("domain_id") or "business_domain",
                    "beginner_definition": dc["real_world_meaning"],
                    "technical_definition": dc["application_representation"],
                    "practical_example": dc["practical_example"],
                    "code_references": dc.get("implementation_references") or [],
                    "related_terms": dc.get("related_concepts") or [],
                }
            )

        # Supplement with any domain models not already represented in Domain Intelligence
        for m in stats["domain_models"][:8]:
            slug = _slugify(m["name"])
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            rel_targets = [e["child"] if e["parent"] == m["name"] else e["parent"] for e in stats["er_edges"] if m["name"] in (e["parent"], e["child"])]
            glossary_items.append(
                {
                    "concept_slug": domain_lesson_slug,
                    "term": m["name"],
                    "slug": slug,
                    "category": "business_entity",
                    "beginner_definition": m["docstring"] or f"Core business entity in {project.name} representing {_humanize(m['name'])}.",
                    "technical_definition": f"`{m['file_path']}` (lines {m['start_line']}–{m['end_line']}). "
                    + (f"Created by {', '.join(m['created_by'][:2])}." if m["created_by"] else "Inspect service layer for write owners."),
                    "practical_example": (
                        f"Connected in the domain model to {', '.join(rel_targets[:3])}."
                        if rel_targets
                        else f"Core persistent record in {project.name}."
                    ),
                    "code_references": [{"file_path": m["file_path"], "symbol": m["name"]}],
                    "related_terms": rel_targets[:4],
                }
            )

        return {"lessons_plan": lessons_plan, "glossary_items": glossary_items}

    def validate_curriculum(state: CurriculumState) -> CurriculumState:
        valid_files = {e.file_path for e in entities}
        valid_symbols = {e.name for e in entities}
        for lp in state.get("lessons_plan", []):
            lp["relevant_files"] = [f for f in lp["relevant_files"] if f in valid_files][:8]
            eval_res = evaluate_lesson_quality(
                lp["content_json"],
                lp["relevant_files"],
                valid_files,
                valid_symbols,
            )
            lp["content_json"]["kt_quality_evaluation"] = eval_res
        return {"validated": True}

    graph = StateGraph(CurriculumState)
    graph.add_node("analyze_repository", analyze_repository)
    graph.add_node("synthesize_architecture", synthesize_architecture)
    graph.add_node("extract_concepts", extract_concepts)
    graph.add_node("identify_prerequisites", identify_prerequisites)
    graph.add_node("generate_curriculum", generate_curriculum)
    graph.add_node("validate_curriculum", validate_curriculum)

    graph.add_edge(START, "analyze_repository")
    graph.add_edge("analyze_repository", "synthesize_architecture")
    graph.add_edge("synthesize_architecture", "extract_concepts")
    graph.add_edge("extract_concepts", "identify_prerequisites")
    graph.add_edge("identify_prerequisites", "generate_curriculum")
    graph.add_edge("generate_curriculum", "validate_curriculum")
    graph.add_edge("validate_curriculum", END)

    # Stage A: Build unified, evidence-backed System Knowledge Model (shared across Stage B, Stage C & UI)
    system_model = build_system_knowledge_model(db, project, user=user)

    final_state: CurriculumState = graph.compile().invoke(
        {
            "project_id": project.id,
            "project_name": project.name,
            "source_type": project.source_type,
            "system_model": system_model,
        }
    )

    project.architecture_summary = {
        **final_state["architecture_summary"],
        "architecture_style": system_model["architecture_style"],
        "system_model": system_model,
    }
    project.tech_stack = {
        "languages": final_state["repo_stats"]["languages"],
        "frameworks": final_state["repo_stats"]["frameworks"],
        "integrations": final_state["repo_stats"]["integrations"],
        "entity_counts": final_state["repo_stats"]["entity_counts"],
    }

    # Upsert Concepts
    existing_concepts = {c.slug: c for c in db.scalars(select(Concept).where(Concept.project_id == project.id)).all()}
    concept_by_slug: dict[str, Concept] = {}
    for cdata in final_state["concepts"]:
        obj = existing_concepts.get(cdata["slug"])
        if obj is None:
            obj = Concept(
                project_id=project.id,
                slug=cdata["slug"],
                name=cdata["name"],
                category=cdata["category"],
                difficulty=cdata["difficulty"],
                summary=cdata["summary"],
                importance_score=cdata["importance_score"],
                related_files=cdata["related_files"],
                related_symbols=cdata["related_symbols"],
            )
            db.add(obj)
        else:
            obj.name = cdata["name"]
            obj.category = cdata["category"]
            obj.summary = cdata["summary"]
            obj.related_files = cdata["related_files"]
            obj.related_symbols = cdata["related_symbols"]
        db.flush()
        concept_by_slug[cdata["slug"]] = obj

    db.query(ConceptPrerequisite).filter(ConceptPrerequisite.project_id == project.id).delete()
    for c_slug, p_slug in final_state.get("prerequisites", []):
        if c_slug in concept_by_slug and p_slug in concept_by_slug and c_slug != p_slug:
            db.add(
                ConceptPrerequisite(
                    project_id=project.id,
                    concept_id=concept_by_slug[c_slug].id,
                    prerequisite_concept_id=concept_by_slug[p_slug].id,
                )
            )

    course = db.scalar(select(Course).where(Course.project_id == project.id).order_by(Course.version.desc()))
    head_sha = repos[0].commit_sha if repos else None
    lessons_plan = final_state["lessons_plan"]
    total_mins = sum(lp["estimated_minutes"] for lp in lessons_plan)

    if course is None:
        course = Course(
            project_id=project.id,
            title=f"Interactive KT Onboarding: {project.name}",
            subtitle=f"Guided senior-engineer walkthrough of {project.name}'s business domain, workflows, entity lifecycles, failures, and change impact.",
            overview=final_state["architecture_summary"].get("purpose"),
            architecture_diagram_mermaid=final_state["architecture_mermaid"],
            total_lessons=len(lessons_plan),
            estimated_minutes=total_mins,
            generated_from_commit=head_sha,
            version=1,
        )
        db.add(course)
        db.flush()
    else:
        course.title = f"Interactive KT Onboarding: {project.name}"
        course.subtitle = f"Guided senior-engineer walkthrough of {project.name}'s business domain, workflows, entity lifecycles, failures, and change impact."
        course.overview = final_state["architecture_summary"].get("purpose")
        course.architecture_diagram_mermaid = final_state["architecture_mermaid"]
        course.total_lessons = len(lessons_plan)
        course.estimated_minutes = total_mins
        course.generated_from_commit = head_sha
        course.version += 1

    existing_lessons_by_concept = {
        l.concept_id: l
        for l in db.scalars(select(Lesson).where(Lesson.course_id == course.id)).all()
        if l.concept_id
    }
    active_concept_ids = {concept_by_slug[lp["concept_slug"]].id for lp in lessons_plan if lp["concept_slug"] in concept_by_slug}
    for old_cid, old_lesson in existing_lessons_by_concept.items():
        if old_cid not in active_concept_ids:
            db.delete(old_lesson)
    db.flush()

    for lp in lessons_plan:
        concept_obj = concept_by_slug.get(lp["concept_slug"])
        existing_lesson = existing_lessons_by_concept.get(concept_obj.id) if concept_obj else None
        if existing_lesson and concept_obj and concept_obj.id in active_concept_ids:
            existing_lesson.level = lp["level"]
            existing_lesson.chapter_title = lp["chapter_title"]
            existing_lesson.order_index = lp["order_index"]
            existing_lesson.title = lp["title"]
            existing_lesson.learning_objective = lp["learning_objective"]
            existing_lesson.difficulty = lp["difficulty"]
            existing_lesson.estimated_minutes = lp["estimated_minutes"]
            existing_lesson.prerequisites = lp["prerequisites"]
            existing_lesson.relevant_files = lp["relevant_files"]
            existing_lesson.relevant_symbols = lp["relevant_symbols"]
            existing_lesson.content_json = lp["content_json"]
            existing_lesson.knowledge_checks = lp["knowledge_checks"]
            existing_lesson.completion_criteria = lp["completion_criteria"]
            existing_lesson.is_outdated = False
            existing_lesson.outdated_reason = None
            existing_lesson.version += 1
        else:
            db.add(
                Lesson(
                    course_id=course.id,
                    project_id=project.id,
                    concept_id=concept_obj.id if concept_obj else None,
                    level=lp["level"],
                    chapter_title=lp["chapter_title"],
                    order_index=lp["order_index"],
                    title=lp["title"],
                    learning_objective=lp["learning_objective"],
                    difficulty=lp["difficulty"],
                    estimated_minutes=lp["estimated_minutes"],
                    prerequisites=lp["prerequisites"],
                    relevant_files=lp["relevant_files"],
                    relevant_symbols=lp["relevant_symbols"],
                    content_json=lp["content_json"],
                    knowledge_checks=lp["knowledge_checks"],
                    completion_criteria=lp["completion_criteria"],
                )
            )

    # Replace stale misclassified glossary entries (like Base / frontend types) with clean domain glossary
    db.query(GlossaryEntry).filter(GlossaryEntry.project_id == project.id).delete()
    for gdata in final_state.get("glossary_items", []):
        c_obj = concept_by_slug.get(gdata.get("concept_slug", ""))
        db.add(
            GlossaryEntry(
                project_id=project.id,
                concept_id=c_obj.id if c_obj else None,
                term=gdata["term"],
                slug=gdata["slug"],
                category=gdata["category"],
                beginner_definition=gdata["beginner_definition"],
                technical_definition=gdata["technical_definition"],
                practical_example=gdata["practical_example"],
                code_references=gdata["code_references"],
                related_terms=gdata["related_terms"],
            )
        )

    db.commit()
    db.refresh(course)
    return course
