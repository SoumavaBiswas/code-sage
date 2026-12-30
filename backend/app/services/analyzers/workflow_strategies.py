"""Pluggable Multi-Modal Workflow Discovery & Deep Sequence Reconstruction.

Discovers authentic end-to-end execution workflows for ANY kind of software system:
1. HTTP / GraphQL / gRPC API Workflows (web backends, microservices, monoliths)
2. Event-Driven / Async Worker & Message Consumer Flows (Kafka, RabbitMQ, NATS, Celery, BullMQ)
3. Data Engineering & ML Pipeline / DAG Flows (Airflow, Dagster, Prefect, dbt, Spark, PyTorch/sklearn)
4. Frontend UI User Journey Flows (Pages/Routes -> Hooks/Stores -> API Clients)
5. CLI Command & Core Public Entrypoint Flows (CLIs, SDKs, Libraries)

Accuracy Principles:
- Filters pure DTO/Response/utility noise into data-exchange labels instead of fake participants.
- Separates raised exception/error types into explicit Mermaid `alt Error (...)` branches.
- Traverses multi-hop call chains (`Endpoint -> Service -> Method -> Persistence / Async Queue / External API`).
- Explicitly distinguishes Verified Static/AST behavior from Static Inference on every hop.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from app.models import CodeEntity, CodeRelationship
from app.services.diagram_engine import build_sequence_diagram

WorkflowDiscoveryStrategy = Callable[
    [list[CodeEntity], dict[str, list[CodeEntity]], dict[str, list[CodeRelationship]], set[str]],
    list[dict[str, Any]],
]

_WORKFLOW_STRATEGIES: list[tuple[int, WorkflowDiscoveryStrategy]] = []

# Pure utility / logging / config helpers that clutter diagrams without adding architectural insight
_UTILITY_NOISE_NAMES = {
    "utc_now", "utcnow", "get_settings", "configure_logging", "get_logger", "logger",
    "get_db", "get_current_user", "dict", "list", "str", "int", "float", "bool",
    "Path", "UUID", "datetime", "timedelta", "timezone", "isinstance", "len",
}
_ASYNC_DISPATCH_HINTS = (
    "enqueue", "delay", "apply_async", "publish", "dispatch", "send_task", "produce",
    "emit_event", "background_task", "add_task", "outbox",
)
_PERSISTENCE_METHOD_HINTS = (
    ("create", "INSERT"),
    ("insert", "INSERT"),
    ("add_", "INSERT"),
    ("save", "UPSERT"),
    ("upsert", "UPSERT"),
    ("update", "UPDATE"),
    ("mark_", "UPDATE"),
    ("delete", "DELETE"),
    ("remove", "DELETE"),
    ("get_by_", "SELECT"),
    ("get_for_", "SELECT"),
    ("find_", "SELECT"),
    ("list_", "SELECT"),
    ("fetch_", "SELECT"),
    ("query", "SELECT"),
)
_EXTERNAL_ADAPTER_HINTS = (
    "adapter", "client", "gateway", "exotel", "twilio", "whatsapp", "gupshup",
    "openai", "gemini", "mistral", "anthropic", "litellm", "stt", "tts",
    "transcribe", "synthesize", "stripe", "s3", "put_bytes", "get_storage", "storage",
    "neo4j", "chroma", "qdrant", "langfuse", "webhook",
)


def register_workflow_strategy(priority: int = 50):
    def _decorator(fn: WorkflowDiscoveryStrategy) -> WorkflowDiscoveryStrategy:
        _WORKFLOW_STRATEGIES.append((priority, fn))
        _WORKFLOW_STRATEGIES.sort(key=lambda pair: pair[0])
        return fn
    return _decorator


def _slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")[:80] or "workflow"


def _is_error_symbol(name: str, entity: CodeEntity | None) -> bool:
    if re.search(r"(Error|Exception|Fault)$", name):
        return True
    if entity and (entity.metadata_json or {}).get("classification") == "error_type":
        return True
    return False


def _is_dto_or_schema_symbol(name: str, entity: CodeEntity | None) -> bool:
    if re.search(r"(Response|Request|DTO|Schema|Result|Payload|Params|Query|Input|Output|Profile|Summary)$", name):
        return True
    if entity and (entity.metadata_json or {}).get("classification") in ("api_schema", "frontend_type"):
        return True
    return False


def _is_utility_noise(name: str) -> bool:
    low = name.lower()
    return name in _UTILITY_NOISE_NAMES or low in ("get_settings", "utc_now", "configure_logging", "_serialize_job", "get_db", "close")


def _participant_label_for_entity(entity: CodeEntity, anchor_name: str) -> str:
    """Group methods under their owning class/module so sequence diagrams stay architectural (not 15 raw helper names)."""
    if entity.name == anchor_name:
        return entity.name
    if entity.entity_type == "method" and entity.qualified_name and "." in entity.qualified_name:
        owner = entity.qualified_name.split(".")[-2]
        if owner and len(owner) >= 3:
            return owner
    # For standalone service/repo functions, group by owning file stem if it's a clearly named service/repo/adapter
    stem = Path(entity.file_path).stem
    if entity.entity_type == "function" and any(k in stem.lower() for k in ("service", "repo", "repository", "adapter", "client", "storage", "outbox", "worker", "manager", "gateway", "graph", "embed")):
        parts = [w.upper() if w.lower() in ("llm", "stt", "tts", "api", "s3", "db") else w.capitalize() for w in re.split(r"[_\-]+", stem) if w]
        if parts:
            return "".join(parts)
    return entity.name


def _classify_hop_behavior(
    rel: CodeRelationship,
    target_name: str,
    target_entity: CodeEntity | None,
    domain_model_names: set[str],
) -> tuple[str, str, str]:
    """Return `(boundary, seq_kind, descriptive_label)` for a single call/data/event hop."""
    rtype = rel.relationship_type
    tlow = target_name.lower()
    fpath_low = (target_entity.file_path.lower() if target_entity else (rel.evidence_file or "").lower())

    # 1. Explicit ORM / DB persistence operations
    if rtype in ("creates_record", "reads_record", "updates_record", "deletes_record"):
        sql_verb = {
            "creates_record": "INSERT",
            "reads_record": "SELECT",
            "updates_record": "UPDATE",
            "deletes_record": "DELETE",
        }[rtype]
        return "persistence", "persistence", f"{sql_verb} {target_name}"

    if target_name in domain_model_names:
        return "persistence", "persistence", f"DB access {target_name}"

    # 2. Explicit Event / Message Broker async boundaries
    if rtype in ("produces_event", "consumes_event"):
        verb = "async publish" if rtype == "produces_event" else "async consume"
        return "async_event", "async", f"{verb} {target_name}"

    if any(h in tlow for h in _ASYNC_DISPATCH_HINTS):
        return "async_event", "async", f"async {target_name}()"

    # 3. External API / Adapter / Storage / Vector DB calls
    if any(h in tlow or h in fpath_low for h in _EXTERNAL_ADAPTER_HINTS):
        return "external_io", "external", f"{target_name}()"

    # 4. Repository / DAO persistence helper methods (e.g. get_by_hash_for_user, update_status, create)
    for prefix, sql_verb in _PERSISTENCE_METHOD_HINTS:
        if tlow == prefix.rstrip("_") or tlow.startswith(prefix):
            if any(seg in fpath_low for seg in ("repo", "repository", "db", "model", "store", "dao", "service", "memory")):
                return "persistence", "persistence", f"{sql_verb} via {target_name}()"

    # 5. UI / Data Pipeline / Normal Synchronous Domain Call
    if target_entity and target_entity.entity_type in ("ui_hook", "ui_component"):
        return "ui_state", "sync", f"invoke {target_name}()"
    if target_entity and target_entity.entity_type in ("pipeline", "ml_model"):
        return "pipeline_stage", "sync", f"run {target_name}()"
    if rtype == "imports":
        return "service_logic", "sync", f"uses {target_name}"
    return "service_logic", "sync", f"{target_name}()"


def _trace_from_anchor(
    anchor: CodeEntity,
    workflow_kind: str,
    trigger_actor: str,
    workflow_label: str,
    scenario_text: str,
    entities_by_name: dict[str, list[CodeEntity]],
    outgoing_rels: dict[str, list[CodeRelationship]],
    domain_model_names: set[str],
    max_stages: int = 9,
) -> dict[str, Any]:
    """Deep multi-hop workflow traversal separating happy path, persistence, async boundaries,
    external calls, data payloads, error paths, and verified vs statically inferred hops.
    """
    return_payload_name: str | None = None
    request_payload_name: str | None = None
    error_paths: list[dict[str, Any]] = []
    seen_errors: set[str] = set()

    # Check immediate outgoing DTOs / Errors on the anchor to enrich request/return & error branches
    for r0 in outgoing_rels.get(anchor.name, []):
        t0 = r0.target_name
        e0 = (entities_by_name.get(t0) or [None])[0]
        if _is_error_symbol(t0, e0) and t0 not in seen_errors:
            seen_errors.add(t0)
            error_paths.append(
                {
                    "name": t0,
                    "raised_in": anchor.name,
                    "file_path": r0.evidence_file or anchor.file_path,
                    "line": r0.evidence_line or anchor.start_line,
                }
            )
        elif _is_dto_or_schema_symbol(t0, e0):
            if any(k in t0.lower() for k in ("response", "result", "dto", "output", "profile")):
                return_payload_name = return_payload_name or t0
            elif any(k in t0.lower() for k in ("request", "input", "payload", "params")):
                request_payload_name = request_payload_name or t0

    entry_lbl = f"{workflow_label} ({request_payload_name})" if request_payload_name else workflow_label
    seq_edges: list[dict[str, Any]] = [
        {
            "source": trigger_actor,
            "target": anchor.name,
            "label": entry_lbl[:46],
            "kind": "async" if workflow_kind == "event_async" else "sync",
            "is_inferred": False,
            "return_label": f"Return {return_payload_name}" if return_payload_name else "Response / Result",
        }
    ]
    stages: list[dict[str, Any]] = [
        {
            "stage": 1,
            "component": anchor.name,
            "file_path": anchor.file_path,
            "line": anchor.start_line,
            "boundary": f"{workflow_kind}_entry",
            "evidence_type": "verified_ast",
            "action": (anchor.docstring.splitlines()[0] if anchor.docstring else scenario_text),
        }
    ]

    visited_symbols = {anchor.name}
    seen_seq_pairs: set[tuple[str, str, str]] = set()
    frontier: list[tuple[str, str, int]] = [(anchor.name, anchor.name, 1)]  # (symbol_name, participant_name, depth)
    persistence_ops: list[str] = []
    async_boundaries: list[str] = []
    external_calls: list[str] = []
    data_exchanges: list[str] = [p for p in (request_payload_name, return_payload_name) if p]

    allowed_rels = (
        "api_invokes", "calls", "creates_record", "reads_record", "updates_record",
        "deletes_record", "produces_event", "consumes_event", "imports",
    )

    while frontier and len(stages) < max_stages:
        curr_sym, curr_participant, depth = frontier.pop(0)
        if depth > 3:
            continue
        rels = outgoing_rels.get(curr_sym, [])
        # Prioritize behavioral edges (CRUD/events/calls) over static imports; prefer non-inferred first
        rels_sorted = sorted(
            rels,
            key=lambda r: (
                1 if r.relationship_type == "imports" else 0,
                1 if r.is_inferred else 0,
                0 if r.relationship_type in ("creates_record", "reads_record", "updates_record", "produces_event") else 1,
            ),
        )
        for rel in rels_sorted:
            if len(stages) >= max_stages:
                break
            if rel.relationship_type not in allowed_rels:
                continue
            if rel.relationship_type == "imports" and (depth > 1 or len(stages) >= 5):
                continue

            tgt = rel.target_name
            if not tgt or tgt == curr_sym or _is_utility_noise(tgt):
                continue

            t_ents = entities_by_name.get(tgt, [])
            te = t_ents[0] if t_ents else None

            # Capture error/exception branches instead of drawing them as happy-path participants!
            if _is_error_symbol(tgt, te):
                if tgt not in seen_errors:
                    seen_errors.add(tgt)
                    error_paths.append(
                        {
                            "name": tgt,
                            "raised_in": curr_sym,
                            "file_path": rel.evidence_file or (te.file_path if te else anchor.file_path),
                            "line": rel.evidence_line or 1,
                        }
                    )
                continue

            # Capture DTO/Request/Response schemas as data exchanges rather than separate actors!
            if _is_dto_or_schema_symbol(tgt, te):
                if tgt not in data_exchanges:
                    data_exchanges.append(tgt)
                if not return_payload_name and any(k in tgt.lower() for k in ("response", "result", "dto")):
                    return_payload_name = tgt
                    seq_edges[0]["return_label"] = f"Return {tgt}"
                continue

            if tgt in visited_symbols:
                continue
            if not te and tgt not in domain_model_names and rel.relationship_type not in ("produces_event", "consumes_event"):
                continue

            visited_symbols.add(tgt)
            boundary, seq_kind, hop_lbl = _classify_hop_behavior(rel, tgt, te, domain_model_names)
            is_inf = bool(rel.is_inferred or rel.relationship_type == "imports")
            ev_type = "inferred_static" if is_inf else "verified_ast"

            if boundary == "persistence":
                target_actor = f"DB ({tgt})" if tgt in domain_model_names else (_participant_label_for_entity(te, anchor.name) if te else f"DB ({tgt})")
                persistence_ops.append(hop_lbl)
            elif boundary == "async_event":
                target_actor = f"AsyncQueue ({tgt})" if rel.relationship_type in ("produces_event", "consumes_event") else "AsyncWorker / Queue"
                async_boundaries.append(f"{tgt} ({'inferred' if is_inf else 'verified'})")
            elif boundary == "external_io":
                target_actor = _participant_label_for_entity(te, anchor.name) if te else tgt
                external_calls.append(f"{target_actor}.{tgt}" if target_actor != tgt else tgt)
            else:
                target_actor = _participant_label_for_entity(te, anchor.name) if te else tgt

            # Avoid duplicate self-arrows when grouped to same participant unless meaningful method call
            edge_sig = (curr_participant, target_actor, hop_lbl)
            if edge_sig not in seen_seq_pairs:
                seen_seq_pairs.add(edge_sig)
                seq_edges.append(
                    {
                        "source": curr_participant,
                        "target": target_actor,
                        "label": hop_lbl,
                        "kind": seq_kind,
                        "is_inferred": is_inf,
                    }
                )

            stages.append(
                {
                    "stage": len(stages) + 1,
                    "component": f"{target_actor}.{tgt}" if (te and target_actor != tgt and te.entity_type in ("method", "function")) else target_actor,
                    "file_path": te.file_path if te else (rel.evidence_file or anchor.file_path),
                    "line": te.start_line if te else (rel.evidence_line or 1),
                    "boundary": boundary,
                    "evidence_type": ev_type,
                    "action": (
                        te.docstring.splitlines()[0]
                        if (te and te.docstring)
                        else f"{hop_lbl} ({'statically inferred' if is_inf else 'verified AST call'})."
                    ),
                }
            )

            # Continue multi-hop traversal into service classes & domain functions (skip terminal DB models)
            if te and boundary not in ("async_event",) and tgt not in domain_model_names:
                frontier.append((te.name, target_actor, depth + 1))

    verified_count = sum(1 for st in stages if st.get("evidence_type") == "verified_ast")
    inferred_count = sum(1 for st in stages if st.get("evidence_type") != "verified_ast")

    return {
        "id": _slug(f"{workflow_kind}-{workflow_label}"),
        "name": workflow_label,
        "workflow_type": workflow_kind,
        "initiating_component": f"{anchor.name} ({anchor.file_path}:L{anchor.start_line})",
        "business_scenario": anchor.docstring.splitlines()[0] if anchor.docstring else scenario_text,
        "stages": stages,
        "persistence_ops": list(dict.fromkeys(persistence_ops)),
        "async_boundaries": list(dict.fromkeys(async_boundaries)),
        "external_calls": list(dict.fromkeys(external_calls)),
        "data_exchanges": list(dict.fromkeys(data_exchanges)),
        "error_paths": error_paths[:6],
        "evidence_summary": {
            "verified_static_steps": verified_count,
            "inferred_static_steps": inferred_count,
            "has_async_boundary": bool(async_boundaries),
            "has_persistence": bool(persistence_ops),
            "has_error_paths": bool(error_paths),
            "runtime_note": "Derived from static AST call/CRUD/decorator analysis; dynamic runtime dispatch and middleware hooks require runtime tracing to verify.",
        },
        "sequence_mermaid": build_sequence_diagram(seq_edges, error_paths=error_paths),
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
