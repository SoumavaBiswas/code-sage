"""Pluggable Multi-Modal Workflow Discovery Strategies.

Discovers authentic end-to-end execution workflows for ANY kind of software system:
1. HTTP / GraphQL / gRPC API Workflows (web backends, microservices, monoliths)
2. Event-Driven / Async Worker & Message Consumer Flows (Kafka, RabbitMQ, NATS, Celery, BullMQ)
3. Data Engineering & ML Pipeline / DAG Flows (Airflow, Dagster, Prefect, dbt, Spark, PyTorch/sklearn)
4. Frontend UI User Journey Flows (Pages/Routes -> Hooks/Stores -> API Clients)
5. CLI Command & Core Public Entrypoint Flows (CLIs, SDKs, Libraries)

New workflow strategies can be registered via `register_workflow_strategy(...)`.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Callable

from app.models import CodeEntity, CodeRelationship
from app.services.diagram_engine import build_sequence_diagram

WorkflowDiscoveryStrategy = Callable[
    [list[CodeEntity], dict[str, list[CodeEntity]], dict[str, list[CodeRelationship]], set[str]],
    list[dict[str, Any]],
]

_WORKFLOW_STRATEGIES: list[tuple[int, WorkflowDiscoveryStrategy]] = []


def register_workflow_strategy(priority: int = 50):
    def _decorator(fn: WorkflowDiscoveryStrategy) -> WorkflowDiscoveryStrategy:
        _WORKFLOW_STRATEGIES.append((priority, fn))
        _WORKFLOW_STRATEGIES.sort(key=lambda pair: pair[0])
        return fn
    return _decorator


def _slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")[:80] or "workflow"


def _trace_from_anchor(
    anchor: CodeEntity,
    workflow_kind: str,
    trigger_actor: str,
    workflow_label: str,
    scenario_text: str,
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
    max_stages: int = 7,
) -> dict[str, Any]:
    """Generic graph traversal from any anchor entity (endpoint, consumer, pipeline, UI page, CLI)."""
    seq_edges: list[tuple[str, str, str]] = [(trigger_actor, anchor.name, workflow_label[:30])]
    stages: list[dict[str, Any]] = [
        {
            "stage": 1,
            "component": anchor.name,
            "file_path": anchor.file_path,
            "line": anchor.start_line,
            "boundary": f"{workflow_kind}_entry",
            "action": (anchor.docstring.splitlines()[0] if anchor.docstring else scenario_text),
        }
    ]
    visited = {anchor.name}
    frontier = [(anchor.name, 1)]
    persistence_ops: list[str] = []
    async_boundaries: list[str] = []

    allowed_rels = (
        "api_invokes", "calls", "creates_record", "reads_record", "updates_record",
        "deletes_record", "produces_event", "consumes_event", "imports",
    )

    while frontier and len(stages) < max_stages:
        curr, depth = frontier.pop(0)
        if depth > 2:
            continue
        rels = outgoing_rels.get(curr, [])
        # Prioritize direct behavioral edges over raw module imports
        rels_sorted = sorted(rels, key=lambda r: 1 if r.relationship_type == "imports" else 0)
        for rel in rels_sorted:
            if rel.relationship_type not in allowed_rels:
                continue
            if rel.relationship_type == "imports" and len(stages) >= 4:
                continue
            tgt = rel.target_name
            if tgt in visited or tgt == curr:
                continue
            t_ents = entities_by_name.get(tgt, [])
            if not t_ents and tgt not in domain_model_names and rel.relationship_type not in ("produces_event", "consumes_event"):
                continue
            visited.add(tgt)
            if rel.relationship_type in ("creates_record", "reads_record", "updates_record", "deletes_record"):
                verb = rel.relationship_type.replace("_record", "")
                persistence_ops.append(f"{verb} `{tgt}`")
                seq_edges.append((curr, tgt, verb))
                stages.append(
                    {
                        "stage": len(stages) + 1,
                        "component": tgt,
                        "file_path": t_ents[0].file_path if t_ents else (rel.evidence_file or anchor.file_path),
                        "line": t_ents[0].start_line if t_ents else (rel.evidence_line or 1),
                        "boundary": "persistence",
                        "action": f"{rel.relationship_type.replace('_', ' ').capitalize()} `{tgt}`.",
                    }
                )
            elif rel.relationship_type in ("produces_event", "consumes_event"):
                async_boundaries.append(tgt)
                action_verb = "publish" if rel.relationship_type == "produces_event" else "consume"
                seq_edges.append((curr, f"Event_{tgt}", f"{action_verb} {tgt}"))
                stages.append(
                    {
                        "stage": len(stages) + 1,
                        "component": f"Event:{tgt}",
                        "file_path": rel.evidence_file or anchor.file_path,
                        "line": rel.evidence_line or 1,
                        "boundary": "async_event",
                        "action": f"{'Publishes' if action_verb == 'publish' else 'Consumes'} asynchronous event `{tgt}`.",
                    }
                )
            elif t_ents:
                te = t_ents[0]
                edge_lbl = "uses" if rel.relationship_type == "imports" else "calls"
                seq_edges.append((curr, te.name, edge_lbl))
                stages.append(
                    {
                        "stage": len(stages) + 1,
                        "component": te.name,
                        "file_path": te.file_path,
                        "line": te.start_line,
                        "boundary": "ui_state" if te.entity_type in ("ui_hook", "ui_component") else (
                            "pipeline_stage" if te.entity_type in ("pipeline", "ml_model") else "service_logic"
                        ),
                        "action": (
                            te.docstring.splitlines()[0]
                            if te.docstring
                            else f"Executes `{te.name}` in `{te.file_path}`."
                        ),
                    }
                )
                frontier.append((te.name, depth + 1))

    return {
        "id": _slug(f"{workflow_kind}-{workflow_label}"),
        "name": workflow_label,
        "workflow_type": workflow_kind,
        "initiating_component": f"{anchor.name} ({anchor.file_path}:L{anchor.start_line})",
        "business_scenario": anchor.docstring.splitlines()[0] if anchor.docstring else scenario_text,
        "stages": stages,
        "persistence_ops": persistence_ops,
        "async_boundaries": async_boundaries,
        "sequence_mermaid": build_sequence_diagram(seq_edges),
    }


@register_workflow_strategy(priority=10)
def discover_api_workflows(
    entities: list[CodeEntity],
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
) -> list[dict[str, Any]]:
    endpoints = [e for e in entities if e.entity_type == "endpoint"]
    if not endpoints:
        return []
    ranked = sorted(
        endpoints,
        key=lambda ep: (
            1 if (ep.metadata_json or {}).get("http_method") in ("POST", "PUT", "PATCH", "RPC", "MUTATION") else 0,
            len(outgoing_rels.get(ep.name, [])),
            ep.complexity,
        ),
        reverse=True,
    )[:5]
    out = []
    for ep in ranked:
        method = (ep.metadata_json or {}).get("http_method") or "API"
        route = (ep.metadata_json or {}).get("route_path") or ep.name
        label = f"{method} {route}" if not route.startswith(method) else route
        out.append(
            _trace_from_anchor(
                ep,
                workflow_kind="api",
                trigger_actor="Client",
                workflow_label=label,
                scenario_text=f"Triggered when a client or upstream service invokes `{label}`.",
                entities_by_name=entities_by_name,
                outgoing_rels=outgoing_rels,
                domain_model_names=domain_model_names,
            )
        )
    return out


@register_workflow_strategy(priority=20)
def discover_event_and_worker_workflows(
    entities: list[CodeEntity],
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
) -> list[dict[str, Any]]:
    consumers = [e for e in entities if e.entity_type in ("event_consumer", "worker")]
    if not consumers:
        return []
    ranked = sorted(consumers, key=lambda c: (len(outgoing_rels.get(c.name, [])), c.complexity), reverse=True)[:4]
    out = []
    for c in ranked:
        topic = (c.metadata_json or {}).get("topic") or c.name
        label = f"Async Flow: {topic}" if not c.name.startswith("consume:") else f"Event Consumer: {topic}"
        out.append(
            _trace_from_anchor(
                c,
                workflow_kind="event_async",
                trigger_actor="Broker",
                workflow_label=label,
                scenario_text=f"Triggered asynchronously when `{topic}` is delivered to `{c.name}`.",
                entities_by_name=entities_by_name,
                outgoing_rels=outgoing_rels,
                domain_model_names=domain_model_names,
            )
        )
    return out


@register_workflow_strategy(priority=25)
def discover_data_ml_pipeline_workflows(
    entities: list[CodeEntity],
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
) -> list[dict[str, Any]]:
    pipelines = [e for e in entities if e.entity_type in ("pipeline", "ml_model")]
    if not pipelines:
        # Also detect pipeline/training orchestration functions by structural path
        pipelines = [
            e for e in entities
            if e.entity_type in ("function", "class")
            and any(seg in f"/{e.file_path.lower()}" for seg in ("/dags/", "/pipelines/", "/etl/", "/training/", "/inference/", "/features/", "/models/"))
            and any(k in e.name.lower() for k in ("run", "train", "transform", "extract", "load", "ingest", "evaluate", "predict", "pipeline", "dag", "build"))
        ]
    if not pipelines:
        return []
    ranked = sorted(pipelines, key=lambda p: (len(outgoing_rels.get(p.name, [])), p.complexity), reverse=True)[:4]
    out = []
    for p in ranked:
        label = f"Pipeline: {p.name}"
        out.append(
            _trace_from_anchor(
                p,
                workflow_kind="data_pipeline",
                trigger_actor="Scheduler",
                workflow_label=label,
                scenario_text=f"Executes data/ML pipeline stage `{p.name}` defined in `{p.file_path}`.",
                entities_by_name=entities_by_name,
                outgoing_rels=outgoing_rels,
                domain_model_names=domain_model_names,
            )
        )
    return out


@register_workflow_strategy(priority=30)
def discover_frontend_ui_workflows(
    entities: list[CodeEntity],
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
) -> list[dict[str, Any]]:
    pages = [e for e in entities if e.entity_type == "ui_page"]
    if not pages:
        pages = [
            e for e in entities
            if e.entity_type in ("function", "class")
            and e.language in ("tsx", "typescript", "javascript")
            and any(seg in f"/{e.file_path.lower()}" for seg in ("/pages/", "/app/", "/views/", "/routes/"))
            and not e.file_path.lower().endswith(("layout.tsx", "layout.ts"))
        ]
    if not pages:
        return []
    ranked = sorted(pages, key=lambda p: (len(outgoing_rels.get(p.name, [])), p.complexity), reverse=True)[:4]
    out = []
    for p in ranked:
        route_hint = (p.metadata_json or {}).get("ui_route") or p.file_path
        label = f"UI Flow: {p.name} ({route_hint})" if route_hint != p.name else f"UI Flow: {p.name}"
        out.append(
            _trace_from_anchor(
                p,
                workflow_kind="frontend_ui",
                trigger_actor="BrowserUser",
                workflow_label=label[:64],
                scenario_text=f"User interacts with `{p.name}` (`{p.file_path}`), triggering client state hooks and API requests.",
                entities_by_name=entities_by_name,
                outgoing_rels=outgoing_rels,
                domain_model_names=domain_model_names,
            )
        )
    return out


@register_workflow_strategy(priority=40)
def discover_cli_and_entrypoint_workflows(
    entities: list[CodeEntity],
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
) -> list[dict[str, Any]]:
    cli_cmds = [e for e in entities if e.entity_type == "cli_command"]
    anchors = cli_cmds
    kind = "cli_command"
    actor = "DeveloperCLI"
    if not anchors:
        # Fallback for libraries / general codebases with no API, event, pipeline, or UI routes
        candidates = [
            e for e in entities
            if e.entity_type in ("function", "method", "class")
            and not e.name.startswith("_")
            and "/tests/" not in f"/{e.file_path.lower()}"
            and not e.file_path.lower().startswith("tests/")
        ]
        candidates.sort(key=lambda e: (len(outgoing_rels.get(e.name, [])), e.complexity), reverse=True)
        anchors = candidates[:3]
        kind = "core_execution"
        actor = "Caller"

    out = []
    for a in anchors[:4]:
        label = f"CLI: {a.name}" if kind == "cli_command" else f"Flow: {a.name}"
        out.append(
            _trace_from_anchor(
                a,
                workflow_kind=kind,
                trigger_actor=actor,
                workflow_label=label,
                scenario_text=f"Invokes `{a.name}` in `{a.file_path}` to execute core processing logic.",
                entities_by_name=entities_by_name,
                outgoing_rels=outgoing_rels,
                domain_model_names=domain_model_names,
            )
        )
    return out


def discover_project_workflows(
    entities: list[CodeEntity],
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
    max_workflows: int = 8,
) -> list[dict[str, Any]]:
    """Run all registered workflow discovery strategies and return the highest-signal diverse workflows."""
    discovered: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for _, strategy in _WORKFLOW_STRATEGIES:
        # Only run generic fallback strategy if specialized strategies produced < 2 workflows
        if strategy is discover_cli_and_entrypoint_workflows and len(discovered) >= 2:
            if not any(e.entity_type == "cli_command" for e in entities):
                continue
        try:
            batch = strategy(entities, entities_by_name, outgoing_rels, domain_model_names)
        except Exception:
            continue
        for wf in batch:
            if wf["id"] not in seen_ids:
                seen_ids.add(wf["id"])
                discovered.append(wf)
            if len(discovered) >= max_workflows:
                return discovered
    return discovered
