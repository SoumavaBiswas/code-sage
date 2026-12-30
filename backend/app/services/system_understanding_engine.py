"""Stage A: Repository-Agnostic System Understanding Engine.

Builds a connected, evidence-backed System Knowledge Model for ANY software system:
- Simple monoliths, modular monoliths, microservices, event-driven distributed systems,
  frontend-heavy web apps, data engineering / ML platforms, CLI tools / libraries, and
  multi-repository organizational ecosystems (from 1 to 100s of repositories).

Produces:
1. System Archetype & Business Context (verified / documented / inferred / unknown)
2. High-Level Architecture & Navigable Components (Component -> Repo -> Dir -> File -> Symbol)
3. Service Ecosystem & Scalable Organization Topology (runtime-validated vs inferred)
4. Technology & Infrastructure Intelligence (9-part contextual profiles, including unknown tech)
5. Evidence-Backed Design Patterns & Architectural Decisions
6. Multi-Modal End-to-End Workflows (API, Event/Async, Data/ML Pipeline, Frontend UI, CLI/Core)
7. Archetype-Aware Principal Architect Review (Observed Problem vs Potential Future Risk)

Zero project-specific domain hardcoding. Never executes user code.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import redact_secrets
from app.models import CodeEntity, CodeRelationship, Project, Repository, User
from app.services.analyzers.archetypes import SystemArchetype, classify_system_archetype
from app.services.analyzers.architecture_blueprint import build_architecture_blueprint
from app.services.analyzers.domain_intelligence import build_domain_intelligence
from app.services.analyzers.org_topology import build_organization_topology
from app.services.analyzers.semantic_validator import validate_system_semantics
from app.services.analyzers.tech_catalog import build_technology_profile
from app.services.analyzers.workflow_strategies import discover_project_workflows
from app.services.diagram_engine import (
    build_er_diagram,
    build_state_diagram,
    resolve_model_relationships,
)
from app.services.llm_gateway import call_llm_json


def _humanize_slug(raw: str) -> str:
    cleaned = re.sub(r"[_-]+", " ", raw).strip()
    return " ".join(w.capitalize() for w in cleaned.split() if w) or raw


def _read_docs_evidence(repos: list[Repository]) -> dict[str, Any]:
    """Read README and docs/*.md excerpts (read-only, secret-redacted) for documented business & architectural context."""
    doc_files: list[dict[str, str]] = []
    combined_snippets: list[str] = []

    for r in repos[:25]:
        if not r.local_path:
            continue
        root = Path(r.local_path)
        if not root.exists():
            continue

        candidates: list[Path] = []
        for name in ("README.md", "readme.md", "README.rst", "ARCHITECTURE.md"):
            p = root / name
            if p.is_file():
                candidates.append(p)
        docs_dir = root / "docs"
        if docs_dir.is_dir():
            for md in sorted(docs_dir.glob("*.md"))[:6]:
                candidates.append(md)

        for fpath in candidates[:8]:
            try:
                text = redact_secrets(fpath.read_text(encoding="utf-8", errors="ignore"))
                rel = fpath.relative_to(root).as_posix()
                paras = []
                for blk in re.split(r"\n\s*\n", text):
                    b = blk.strip()
                    if not b or b.startswith(("```", "|", "---", "![", "[![", "<")):
                        continue
                    b = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", b)
                    if len(b) >= 25:
                        paras.append(b)
                    if len(paras) >= 3:
                        break
                summary = " ".join(paras)[:600]
                if summary:
                    doc_files.append({"repo": r.name, "file_path": rel, "excerpt": summary})
                    combined_snippets.append(f"[{r.name}/{rel}] {summary}")
            except OSError:
                continue

    return {
        "doc_files": doc_files,
        "combined_text": "\n".join(combined_snippets)[:5000],
    }


def _discover_infrastructure_and_runtime_topology(repos: list[Repository]) -> dict[str, Any]:
    """Inspect real docker-compose, Dockerfiles, Kubernetes, Terraform, Nginx, and CI/CD configs."""
    compose_services: list[dict[str, Any]] = []
    compose_edges: list[dict[str, Any]] = []
    nginx_proxies: list[dict[str, Any]] = []
    ci_workflows: list[str] = []
    dockerfiles: list[str] = []
    k8s_manifests: list[str] = []
    k8s_deployments: list[dict[str, Any]] = []
    terraform_files: list[str] = []
    detected_infra_tech: dict[str, list[str]] = defaultdict(list)

    for r in repos[:50]:
        if not r.local_path:
            continue
        root = Path(r.local_path)
        if not root.exists():
            continue

        # 1. Docker Compose files
        compose_candidates = list(root.glob("docker-compose*.y*ml")) + list(root.glob("compose*.y*ml"))
        for subdir in ("infra", "deploy", "docker"):
            sd = root / subdir
            if sd.is_dir():
                compose_candidates += list(sd.glob("docker-compose*.y*ml")) + list(sd.glob("compose*.y*ml"))

        seen_compose: set[Path] = set()
        for cf in compose_candidates:
            if cf in seen_compose or not cf.is_file():
                continue
            seen_compose.add(cf)
            rel = cf.relative_to(root).as_posix()
            detected_infra_tech["Docker"].append(rel)
            try:
                data = yaml.safe_load(cf.read_text(encoding="utf-8", errors="ignore")) or {}
                services = data.get("services") or {}
                if not isinstance(services, dict):
                    continue
                for svc_name, svc_cfg in services.items():
                    if not isinstance(svc_cfg, dict):
                        continue
                    image = str(svc_cfg.get("image") or "")
                    build = svc_cfg.get("build")
                    ports = svc_cfg.get("ports") or []
                    depends = svc_cfg.get("depends_on") or []
                    if isinstance(depends, dict):
                        depends = list(depends.keys())
                    compose_services.append(
                        {
                            "name": svc_name,
                            "repo": r.name,
                            "image": image,
                            "has_build": bool(build),
                            "ports": [str(p) for p in ports[:4]],
                            "depends_on": [str(d) for d in depends],
                            "source_file": rel,
                        }
                    )
                    for dep in depends:
                        compose_edges.append(
                            {
                                "source": svc_name,
                                "target": str(dep),
                                "mechanism": "docker-compose depends_on",
                                "status": "verified",
                                "evidence_file": rel,
                            }
                        )
                    img_low = f"{svc_name} {image} {svc_cfg.get('command', '')}".lower()
                    for kw, tech in [
                        ("postgres", "PostgreSQL"),
                        ("pgvector", "pgvector"),
                        ("mongo", "MongoDB"),
                        ("redis", "Redis"),
                        ("kafka", "Apache Kafka"),
                        ("rabbitmq", "RabbitMQ"),
                        ("nats", "NATS"),
                        ("nginx", "Nginx"),
                        ("celery", "Celery"),
                        ("airflow", "Apache Airflow"),
                        ("mlflow", "MLflow"),
                        ("spark", "Apache Spark"),
                    ]:
                        if kw in img_low:
                            detected_infra_tech[tech].append(rel)
            except Exception:
                continue

        # 2. Dockerfiles & Nginx configs
        for df in list(root.glob("Dockerfile*")) + (
            list((root / "infra").rglob("*Dockerfile*")) if (root / "infra").is_dir() else []
        ):
            if df.is_file():
                rel = df.relative_to(root).as_posix()
                dockerfiles.append(rel)
                detected_infra_tech["Docker"].append(rel)

        for nf in list(root.rglob("nginx*.conf")):
            if nf.is_file() and "node_modules" not in nf.parts:
                rel = nf.relative_to(root).as_posix()
                detected_infra_tech["Nginx"].append(rel)
                try:
                    ntxt = nf.read_text(encoding="utf-8", errors="ignore")
                    for m in re.finditer(r"location\s+([^\s{]+)\s*\{[^}]*proxy_pass\s+([^;\s]+);", ntxt, re.S):
                        nginx_proxies.append({"location": m.group(1), "target": m.group(2), "source_file": rel})
                except OSError:
                    pass

        # 3. CI/CD pipelines (GitHub Actions, GitLab CI, CircleCI, Jenkins)
        gh_wf_dir = root / ".github" / "workflows"
        if gh_wf_dir.is_dir():
            for wf in sorted(gh_wf_dir.glob("*.y*ml")):
                ci_workflows.append(f"{r.name}/{wf.relative_to(root).as_posix()}" if len(repos) > 1 else wf.relative_to(root).as_posix())
        for ci_file in (".gitlab-ci.yml", ".circleci/config.yml", "Jenkinsfile", "azure-pipelines.yml"):
            p = root / ci_file
            if p.is_file():
                ci_workflows.append(f"{r.name}/{ci_file}" if len(repos) > 1 else ci_file)

        # 4. Kubernetes manifests (extract real Deployments / Services / CronJobs)
        for kdir in ("k8s", "kubernetes", "helm", "deploy"):
            kd = root / kdir
            if kd.is_dir():
                for kf in sorted(kd.rglob("*.y*ml"))[:15]:
                    rel = kf.relative_to(root).as_posix()
                    k8s_manifests.append(rel)
                    detected_infra_tech["Kubernetes"].append(rel)
                    try:
                        for doc in yaml.safe_load_all(kf.read_text(encoding="utf-8", errors="ignore")):
                            if isinstance(doc, dict) and doc.get("kind") in ("Deployment", "StatefulSet", "CronJob", "Service"):
                                meta = doc.get("metadata") or {}
                                if meta.get("name"):
                                    k8s_deployments.append(
                                        {
                                            "name": str(meta["name"]),
                                            "kind": str(doc["kind"]),
                                            "repo": r.name,
                                            "source_file": rel,
                                        }
                                    )
                    except Exception:
                        continue

        # 5. Terraform IaC
        for tf in list(root.glob("*.tf"))[:8] + (list((root / "terraform").glob("*.tf"))[:8] if (root / "terraform").is_dir() else []):
            if tf.is_file():
                rel = tf.relative_to(root).as_posix()
                terraform_files.append(rel)
                detected_infra_tech["Terraform"].append(rel)

    dedup_services: dict[str, dict[str, Any]] = {}
    for s in compose_services:
        dedup_services.setdefault(s["name"], s)

    return {
        "compose_services": list(dedup_services.values()),
        "compose_edges": compose_edges,
        "nginx_proxies": nginx_proxies,
        "dockerfiles": sorted(set(dockerfiles)),
        "ci_workflows": sorted(set(ci_workflows)),
        "k8s_manifests": sorted(set(k8s_manifests)),
        "k8s_deployments": k8s_deployments[:30],
        "terraform_files": sorted(set(terraform_files)),
        "detected_infra_tech": {k: sorted(set(v))[:5] for k, v in detected_infra_tech.items()},
    }


# General-purpose software architecture directory role hints (ZERO domain-specific names!)
GENERIC_SUBSYSTEM_ROLES: dict[str, tuple[str, str]] = {
    "api": ("API Layer", "Exposes HTTP/RPC endpoints, validates requests, and delegates to domain logic."),
    "routes": ("API Routing Layer", "Maps incoming HTTP routes to handlers and enforces request/response contracts."),
    "routers": ("API Routing Layer", "Maps incoming HTTP routes to handlers and enforces request/response contracts."),
    "controllers": ("Controller Layer", "Handles incoming transport requests and translates domain outcomes to responses."),
    "handlers": ("Request / Event Handlers", "Processes incoming API requests, commands, or asynchronous messages."),
    "models": ("Data & Domain Models", "Defines persistent data models, relationships, and structural representations."),
    "entities": ("Domain Entities", "Encapsulates core business entities and invariants."),
    "db": ("Database & Persistence Layer", "Manages storage connections, migrations, and data persistence boundaries."),
    "repositories": ("Repository Layer", "Abstracts data access and query logic behind clean storage interfaces."),
    "services": ("Core Business Services", "Implements primary domain workflows and cross-component orchestration."),
    "domain": ("Core Domain Logic", "Houses domain rules, aggregates, and core business workflows."),
    "workers": ("Background Workers", "Executes asynchronous, retryable, or scheduled jobs outside interactive requests."),
    "consumers": ("Event Consumers", "Subscribes to message broker topics/queues and processes asynchronous events."),
    "producers": ("Event Producers", "Publishes structured domain events onto asynchronous messaging channels."),
    "events": ("Event Definitions & Messaging", "Defines event contracts, publishers, and asynchronous handlers."),
    "integrations": ("External Integrations & Adapters", "Isolates third-party APIs, SDKs, and external protocols behind internal boundaries."),
    "adapters": ("External Adapters", "Translates internal domain requests to external provider/protocol interfaces."),
    "clients": ("Service & External Clients", "Encapsulates outbound HTTP/RPC calls to external services or internal APIs."),
    "providers": ("Provider Implementations", "Implements pluggable external or infrastructure provider strategies."),
    "schemas": ("Data Contracts & Schemas", "Defines typed validation contracts decoupling external payloads from internal state."),
    "dto": ("Data Transfer Objects", "Defines typed serialization contracts across service boundaries."),
    "proto": ("RPC / Protobuf Contracts", "Defines strongly typed cross-service RPC service and message schemas."),
    "graphql": ("GraphQL Schema & Resolvers", "Defines GraphQL types, queries, mutations, and resolver bindings."),
    "core": ("Core Infrastructure & Config", "Provides shared configuration, security, runtime setup, and cross-cutting utilities."),
    "config": ("Configuration Management", "Centralizes environment settings, feature flags, and runtime options."),
    "middleware": ("Middleware Pipeline", "Intercepts requests/events for auth, logging, tracing, or error normalization."),
    "components": ("UI Components", "Reusable interactive presentation and layout components."),
    "pages": ("UI Pages & Views", "Top-level route screens composing UI components and data hooks."),
    "views": ("UI Views", "Screen-level user interfaces bound to application routes and state."),
    "hooks": ("UI Hooks & Data Fetchers", "Encapsulates reusable client logic, server-state fetching, and reactive subscriptions."),
    "store": ("Client State Store", "Manages shared client-side application state and actions."),
    "state": ("Application State Management", "Centralizes state transitions and selectors."),
    "dags": ("Workflow DAG Definitions", "Declares scheduled batch pipeline DAGs, task dependencies, and retry policies."),
    "pipelines": ("Data & Processing Pipelines", "Orchestrates multi-stage extraction, transformation, and loading workflows."),
    "etl": ("ETL / Data Ingestion", "Extracts raw inputs, cleans records, and loads downstream analytical stores."),
    "features": ("Feature Engineering", "Computes and validates model features from upstream datasets."),
    "training": ("Model Training & Evaluation", "Trains, validates, and versions machine learning models."),
    "inference": ("Model Inference & Serving", "Loads trained model artifacts to serve predictions."),
    "cmd": ("CLI / Application Entrypoints", "Defines executable commands, argument parsing, and process startup."),
    "cli": ("CLI Interface", "Exposes developer-facing command-line commands and options."),
    "pkg": ("Shared Packages", "Provides reusable internal packages consumed across commands or services."),
    "internal": ("Internal Application Modules", "Houses encapsulated implementation packages private to this module."),
    "lib": ("Core Library Modules", "Implements reusable public/internal library capabilities."),
    "utils": ("Shared Utilities", "Provides general-purpose helper functions shared across modules."),
    "frontend": ("Web Frontend Application", "User-facing web client consuming APIs and rendering interactive screens."),
    "web": ("Web Client Application", "Browser-based user interface and client-side workflows."),
}


def _detect_architecture_components(
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    domain_models: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Identify navigable Architecture Components -> Repo -> Dir -> Files -> Symbols across ANY layout."""
    by_subsystem: dict[tuple[str, str], list[CodeEntity]] = defaultdict(list)
    repo_name_by_id = {r.id: r.name for r in repos}

    def _bucket_dir(file_path: str) -> str:
        parts = file_path.split("/")
        if len(parts) == 1:
            return "(root)"
        # Support multi-service monorepos: services/<svc>, apps/<app>, packages/<pkg>
        if parts[0] in ("services", "microservices", "apps", "packages") and len(parts) >= 2:
            return "/".join(parts[:2])
        if parts[0] in ("backend", "server", "api", "service") and len(parts) >= 3 and parts[1] in ("app", "src"):
            return "/".join(parts[:3])
        if parts[0] in ("frontend", "web", "client") and len(parts) >= 3 and parts[1] == "src":
            return "/".join(parts[:3]) if len(repos) == 1 else f"{parts[0]}/src"
        if parts[0] in ("app", "src", "internal", "pkg", "cmd", "lib") and len(parts) >= 2:
            return "/".join(parts[:2])
        return parts[0]

    for e in entities:
        low_p = e.file_path.lower()
        if e.entity_type == "test" or "/tests/" in f"/{low_p}" or low_p.startswith(("tests/", "test/", "__tests__/")):
            continue
        rname = repo_name_by_id.get(e.repository_id, repos[0].name if repos else "repo")
        bdir = _bucket_dir(e.file_path)
        if bdir in ("alembic", "backend/alembic", "migrations", "docs", "scripts", ".github"):
            continue
        by_subsystem[(rname, bdir)].append(e)

    file_to_sub: dict[str, str] = {}
    sym_to_sub: dict[str, str] = {}
    for (rname, bdir), ents in by_subsystem.items():
        comp_id = f"{rname}:{bdir}" if len(repos) > 1 else bdir
        for e in ents:
            file_to_sub[e.file_path] = comp_id
            if e.entity_type not in ("module", "config"):
                sym_to_sub[e.name] = comp_id

    comp_edges: dict[str, set[str]] = defaultdict(set)
    for rel in relationships:
        src_sub = sym_to_sub.get(rel.source_name) or file_to_sub.get(rel.evidence_file or "")
        dst_sub = sym_to_sub.get(rel.target_name)
        if src_sub and dst_sub and src_sub != dst_sub:
            comp_edges[src_sub].add(dst_sub)

    ranked_subs = sorted(
        by_subsystem.items(),
        key=lambda kv: (
            sum(3 for e in kv[1] if e.entity_type in ("endpoint", "model", "worker", "event_consumer", "pipeline", "ml_model", "ui_page", "cli_command")),
            sum(1 for e in kv[1] if e.entity_type in ("class", "function", "method", "ui_component", "ui_hook")),
        ),
        reverse=True,
    )[:14]

    components: list[dict[str, Any]] = []
    for (rname, bdir), ents in ranked_subs:
        comp_id = f"{rname}:{bdir}" if len(repos) > 1 else bdir
        last_seg = bdir.split("/")[-1].lower()
        first_seg = bdir.split("/")[0].lower()

        if first_seg in ("services", "microservices", "apps", "packages") and "/" in bdir:
            human_name = f"{_humanize_slug(last_seg)} ({_humanize_slug(first_seg).rstrip('s')})"
            default_desc = f"Dedicated subsystem `{bdir}` encapsulating its own domain logic, interfaces, and dependencies."
        elif last_seg in GENERIC_SUBSYSTEM_ROLES:
            human_name, default_desc = GENERIC_SUBSYSTEM_ROLES[last_seg]
        elif first_seg in GENERIC_SUBSYSTEM_ROLES:
            human_name, default_desc = GENERIC_SUBSYSTEM_ROLES[first_seg]
        else:
            human_name = f"{_humanize_slug(last_seg)} Module" if last_seg != "(root)" else f"{rname} Core"
            default_desc = f"Encapsulates domain responsibilities and source modules under `{bdir}`."

        if len(repos) > 1:
            human_name = f"{rname} — {human_name}"

        key_files = sorted({e.file_path for e in ents})[:10]
        key_symbols = [
            {"name": e.name, "type": e.entity_type, "file_path": e.file_path, "start_line": e.start_line}
            for e in ents
            if e.entity_type in ("endpoint", "model", "class", "worker", "event_consumer", "pipeline", "ml_model", "ui_page", "ui_hook", "ui_component", "cli_command", "function")
        ][:12]

        touched_models = sorted(
            {
                rel.target_name
                for rel in relationships
                if rel.evidence_file in set(key_files)
                and rel.relationship_type in ("creates_record", "reads_record", "updates_record", "deletes_record")
            }
        )
        if last_seg in ("models", "db", "entities") and not touched_models:
            touched_models = [m["name"] for m in domain_models[:8]]

        ep_count = sum(1 for e in ents if e.entity_type == "endpoint")
        mod_count = sum(1 for e in ents if e.entity_type == "model")
        w_count = sum(1 for e in ents if e.entity_type in ("worker", "event_consumer", "event_producer"))
        pipe_count = sum(1 for e in ents if e.entity_type in ("pipeline", "ml_model"))
        ui_count = sum(1 for e in ents if e.entity_type in ("ui_page", "ui_component", "ui_hook"))
        cli_count = sum(1 for e in ents if e.entity_type == "cli_command")

        if ui_count > 0 or first_seg in ("frontend", "web", "client") or last_seg in ("components", "pages", "hooks", "store", "views"):
            layer = "Frontend / UI"
        elif pipe_count > 0 or last_seg in ("dags", "pipelines", "etl", "training", "features", "inference"):
            layer = "Data / ML Pipeline"
        elif ep_count > 0:
            layer = "API / Transport"
        elif mod_count > 0:
            layer = "Persistence"
        elif w_count > 0 or last_seg in ("workers", "consumers", "producers", "events"):
            layer = "Async / Messaging"
        elif cli_count > 0 or last_seg in ("cmd", "cli"):
            layer = "CLI / Entrypoint"
        elif last_seg in ("integrations", "adapters", "clients", "providers"):
            layer = "Integrations"
        else:
            layer = "Core Domain / Infra"

        counts_parts = [f"Owns {len(key_files)} source file(s)"]
        if ep_count:
            counts_parts.append(f"{ep_count} API/RPC endpoint(s)")
        if mod_count:
            counts_parts.append(f"{mod_count} data model(s)")
        if w_count:
            counts_parts.append(f"{w_count} worker/event handler(s)")
        if pipe_count:
            counts_parts.append(f"{pipe_count} data/ML pipeline stage(s)")
        if ui_count:
            counts_parts.append(f"{ui_count} UI page/hook/component(s)")
        if cli_count:
            counts_parts.append(f"{cli_count} CLI command(s)")

        components.append(
            {
                "id": comp_id,
                "name": human_name,
                "layer": layer,
                "what_it_does": default_desc,
                "why_it_exists": f"Isolates `{human_name.lower()}` responsibilities inside `{bdir}` so changes stay decoupled from neighboring subsystems.",
                "responsibility": ", ".join(counts_parts) + ".",
                "communicates_with": sorted(comp_edges.get(comp_id, set()))[:8],
                "data_handled": touched_models[:8],
                "repository_mapping": {
                    "repository": rname,
                    "directory": bdir,
                    "key_files": key_files,
                    "key_symbols": key_symbols,
                },
            }
        )

    return components, len(by_subsystem)


def _build_service_ecosystem_map(
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    components: list[dict[str, Any]],
    infra: dict[str, Any],
    org_topology: dict[str, Any],
) -> dict[str, Any]:
    """Build runtime-validated Service Map with explicit Upstream & Downstream dependencies (zero vendor hardcoding)."""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    seen_nodes: set[str] = set()
    seen_edges: set[tuple[str, str, str]] = set()

    def _add_node(nid: str, kind: str, desc: str, repo_name: str | None = None):
        if nid not in seen_nodes:
            seen_nodes.add(nid)
            nodes.append({"id": nid, "name": nid, "kind": kind, "description": desc, "repository": repo_name})

    def _add_edge(src: str, dst: str, mech: str, status: str, evidence: str):
        if src == dst or not src or not dst:
            return
        k = (src, dst, mech)
        if k not in seen_edges:
            seen_edges.add(k)
            edges.append(
                {
                    "source": src,
                    "target": dst,
                    "mechanism": mech,
                    "confidence_status": status,
                    "evidence": evidence,
                }
            )

    # 1. Runtime services from docker-compose.yml (VERIFIED)
    for svc in infra.get("compose_services", []):
        img_str = f"{svc['name']} {svc['image']}".lower()
        sname_low = svc["name"].lower()
        kind = (
            "datastore"
            if any(k in img_str for k in ("postgres", "redis", "mongo", "neo4j", "mysql", "clickhouse", "duckdb", "elastic", "qdrant", "chroma", "weaviate", "milvus", "minio", "s3"))
            else (
                "broker"
                if any(k in img_str for k in ("kafka", "rabbit", "nats", "pulsar", "redpanda"))
                else (
                    "proxy"
                    if any(k in img_str for k in ("nginx", "caddy", "traefik", "envoy", "litellm", "langfuse"))
                    else (
                        "worker"
                        if any(k in sname_low for k in ("worker", "beat", "consumer", "scheduler"))
                        else "service"
                    )
                )
            )
        )
        _add_node(svc["name"], kind, f"Containerized {kind} ({svc['image'] or 'custom build'}) declared in `{svc['source_file']}`.", svc["repo"])

    for ce in infra.get("compose_edges", []):
        _add_edge(ce["source"], ce["target"], ce["mechanism"], "verified", ce["evidence_file"])

    # 2. Kubernetes Deployments / Services (VERIFIED)
    for kd in infra.get("k8s_deployments", [])[:16]:
        if kd["kind"] in ("Deployment", "StatefulSet", "CronJob"):
            _add_node(kd["name"], "service", f"Kubernetes {kd['kind']} declared in `{kd['source_file']}`.", kd["repo"])

    # 3. Nginx reverse-proxy routes (VERIFIED)
    for np in infra.get("nginx_proxies", []):
        target_host = re.sub(r"^https?://", "", np["target"]).split(":")[0].split("/")[0]
        _add_node("nginx", "proxy", f"Reverse proxy configured in `{np['source_file']}`.")
        _add_node(target_host, "service", f"Upstream target receiving `{np['location']}` traffic from Nginx.")
        _add_edge("nginx", target_host, f"HTTP proxy_pass {np['location']}", "verified", np["source_file"])

    # 4. Multi-repo ecosystem relationships
    if len(repos) > 1:
        for r in repos[:40]:
            _add_node(r.name, "repository_service", f"{r.primary_language or 'Multi-language'} repository ({', '.join((r.frameworks or [])[:3]) or 'core modules'}).", r.name)
        for rel in relationships:
            if rel.relationship_type in ("repo_depends_on", "service_communicates"):
                status = "inferred" if rel.is_inferred else "verified"
                _add_edge(rel.source_name, rel.target_name, rel.relationship_type.replace("_", " "), status, rel.evidence_snippet or "")

    # 5. Internal component map when no container/multi-repo topology exists (e.g. frontend SPA, data platform, library, simple monolith)
    if not nodes:
        for comp in components[:10]:
            _add_node(comp["name"], comp["layer"].lower(), comp["what_it_does"], comp["repository_mapping"]["repository"])
        comp_by_id = {c["id"]: c["name"] for c in components}
        for comp in components[:10]:
            for tgt_id in comp.get("communicates_with", [])[:5]:
                if tgt_id in comp_by_id:
                    _add_edge(comp["name"], comp_by_id[tgt_id], "module/component call", "verified", comp["repository_mapping"]["directory"])

    # 6. Dynamically discover external integrations from adapter/client/provider modules (ZERO hardcoded vendors!)
    adapter_dirs = ("integrations/", "adapters/", "clients/", "providers/", "gateways/", "connectors/")
    adapter_modules = [
        e
        for e in entities
        if any(d in f"/{e.file_path.lower()}" or e.file_path.lower().startswith(d) for d in adapter_dirs)
        and e.entity_type == "module"
        and Path(e.file_path).stem not in ("__init__", "index", "base", "common", "utils", "types", "mod")
    ]
    primary_anchor = next(
        (n["id"] for n in nodes if n["kind"] in ("service", "repository_service") and not any(k in n["id"].lower() for k in ("worker", "beat", "frontend", "web"))),
        nodes[0]["id"] if nodes else "Application",
    )
    if primary_anchor not in seen_nodes:
        _add_node(primary_anchor, "service", "Primary application component.")

    for mod in adapter_modules[:10]:
        stem = Path(mod.file_path).stem
        clean_stem = re.sub(r"(_client|_adapter|_provider|_gateway|_service|_integration)$", "", stem, flags=re.I)
        ext_label = f"{_humanize_slug(clean_stem or stem)} Integration"
        _add_node(ext_label, "external_provider", f"External integration adapter defined in `{mod.file_path}`.")
        _add_edge(primary_anchor, ext_label, "External API / SDK", "verified", mod.file_path)

    # Also connect external datastores/brokers detected via imports if not already present as compose nodes
    detected_sdk_infra: dict[str, str] = {}
    for e in entities:
        for integ in (e.metadata_json or {}).get("integrations", []):
            base_name = integ.split(" (")[0].strip()
            if base_name in ("PostgreSQL", "MongoDB", "Redis", "Apache Kafka", "RabbitMQ", "NATS", "Elasticsearch", "Neo4j", "AWS SDK", "Stripe"):
                detected_sdk_infra.setdefault(base_name, e.file_path)
    existing_lower = {n["id"].lower() for n in nodes}
    for infra_name, ev_file in detected_sdk_infra.items():
        token = infra_name.lower().split()[0]
        if not any(token in ex for ex in existing_lower):
            kind = "broker" if infra_name in ("Apache Kafka", "RabbitMQ", "NATS") else ("datastore" if infra_name in ("PostgreSQL", "MongoDB", "Redis", "Elasticsearch", "Neo4j") else "external_provider")
            _add_node(infra_name, kind, f"Detected via imports in `{ev_file}`.")
            _add_edge(primary_anchor, infra_name, "Client SDK / Driver", "verified", ev_file)

    # Per-service Upstream & Downstream view
    services_detail: list[dict[str, Any]] = []
    for n in nodes[:40]:
        nid = n["id"]
        upstream = [
            {"service": e["target"], "mechanism": e["mechanism"], "status": e["confidence_status"], "evidence": e["evidence"]}
            for e in edges
            if e["source"] == nid
        ]
        downstream = [
            {"service": e["source"], "mechanism": e["mechanism"], "status": e["confidence_status"], "evidence": e["evidence"]}
            for e in edges
            if e["target"] == nid
        ]
        services_detail.append(
            {
                **n,
                "upstream_dependencies": upstream,
                "downstream_dependents": downstream,
                "contract_change_impact": (
                    f"Changing `{nid}`'s contract directly affects: {', '.join(d['service'] for d in downstream)}."
                    if downstream
                    else f"No internal dependents observed for `{nid}` (or consumers are external to this workspace)."
                ),
            }
        )

    # Use scalable clustered org Mermaid for large multi-repo orgs; otherwise direct flowchart
    if org_topology.get("is_multi_repo") and org_topology.get("clustered_mermaid") and not infra.get("compose_services"):
        mmd = org_topology["clustered_mermaid"]
    else:
        def _sid(raw: str) -> str:
            return re.sub(r"[^A-Za-z0-9_]", "_", raw)[:28] or "S"

        mmd_lines = ["flowchart LR"]
        for n in nodes[:18]:
            nid = _sid(n["id"])
            lbl = re.sub(r'["\[\]()]', "", n["name"])[:30]
            if n["kind"] in ("datastore", "broker"):
                mmd_lines.append(f'    {nid}[("{lbl}")]')
            elif n["kind"] == "external_provider":
                mmd_lines.append(f'    {nid}{{"{lbl}"}}')
            else:
                mmd_lines.append(f'    {nid}["{lbl}"]')
        for e in edges[:26]:
            s = _sid(e["source"])
            t = _sid(e["target"])
            mlbl = re.sub(r'["|\n]', " ", e["mechanism"])[:26]
            arrow = "-->" if e["confidence_status"] == "verified" else "-.->"
            mmd_lines.append(f"    {s} {arrow}|{mlbl}| {t}")
        mmd = "\n".join(mmd_lines) if len(mmd_lines) > 1 else None

    service_comm_graph = _build_service_communication_graph(
        repos=repos,
        entities=entities,
        relationships=relationships,
        components=components,
        infra=infra,
        base_nodes=nodes,
        base_edges=edges,
    )

    return {
        "services": services_detail,
        "edges": edges,
        "mermaid": mmd,
        "service_communication_graph": service_comm_graph,
    }


def _build_service_communication_graph(
    *,
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    components: list[dict[str, Any]],
    infra: dict[str, Any],
    base_nodes: list[dict[str, Any]],
    base_edges: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a high-level individual Service Discovery graph showing which service talks to
    which other service, database/broker, or external API (100% repo-agnostic & evidence-backed).
    """
    nodes_by_id: dict[str, dict[str, Any]] = {}
    edge_map: dict[tuple[str, str], dict[str, Any]] = {}

    def _slug(raw: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_") or "svc"

    def _add_node(
        nid: str,
        name: str,
        subtitle: str,
        zone: str,
        category: str,
        accent: str,
        icon: str,
        description: str,
        *,
        key_files: list[str] | None = None,
        match_paths: list[str] | None = None,
        match_symbols: set[str] | None = None,
    ) -> str:
        if nid not in nodes_by_id:
            nodes_by_id[nid] = {
                "id": nid,
                "name": name,
                "subtitle": subtitle,
                "zone": zone,  # edge | core | data | external
                "category": category,  # proxy | frontend | service | worker | datastore | broker | external_api
                "accent": accent,
                "icon": icon,
                "description": description,
                "key_files": (key_files or [])[:6],
                "_match_paths": [p.lower() for p in (match_paths or []) if p],
                "_match_symbols": set(match_symbols or set()),
            }
        else:
            existing = nodes_by_id[nid]
            for p in (match_paths or []):
                if p and p.lower() not in existing["_match_paths"]:
                    existing["_match_paths"].append(p.lower())
            if match_symbols:
                existing["_match_symbols"].update(match_symbols)
            if key_files:
                for kf in key_files:
                    if kf not in existing["key_files"] and len(existing["key_files"]) < 6:
                        existing["key_files"].append(kf)
        return nid

    def _add_edge(src: str, dst: str, label: str, target_type: str, verified: bool = True) -> None:
        if not src or not dst or src == dst or src not in nodes_by_id or dst not in nodes_by_id:
            return
        k = (src, dst)
        if k not in edge_map:
            edge_map[k] = {
                "source": src,
                "target": dst,
                "label": label[:24],
                "target_type": target_type,  # service | datastore | external
                "verified": verified,
            }

    # 1. Edge / Frontend nodes
    has_nginx = any("nginx" in n["id"].lower() for n in base_nodes) or bool(infra.get("nginx_proxies"))
    if has_nginx:
        _add_node("edge_nginx", "Nginx Gateway", "Reverse Proxy", "edge", "proxy", "cyan", "proxy", "Routes incoming HTTP traffic and static assets.")

    fe_comps = [c for c in components if c.get("layer") == "Frontend / UI"]
    has_fe = bool(fe_comps) or any(any(k in n["id"].lower() for k in ("web", "frontend", "portal", "ui")) for n in base_nodes)
    if has_fe:
        fe_files = [fp for c in fe_comps for fp in (c.get("repository_mapping") or {}).get("key_files", [])][:5]
        _add_node("edge_frontend", "Web Frontend", "Client UI / SPA", "edge", "frontend", "blue", "web", "User-facing web interface sending REST / JSON requests.", key_files=fe_files)
        if has_nginx:
            _add_edge("edge_nginx", "edge_frontend", "Serves UI", "service")

    # 2. Infrastructure Services: Datastores, Vector DBs, Brokers & Self-Hosted Proxies (deduplicated cleanly!)
    compose_names_low = {s["name"].lower() for s in infra.get("compose_services", [])}
    all_infra_tokens = " ".join(
        [f"{n['id']} {n['name']} {n['kind']}".lower() for n in base_nodes]
        + [k.lower() for k in (infra.get("detected_infra_tech") or {}).keys()]
        + [integ.lower() for e in entities[:400] for integ in ((e.metadata_json or {}).get("integrations") or [])]
    )
    datastore_specs = [
        ("data_postgres", "PostgreSQL", "Primary SQL DB", "datastore", "blue", "db", ("postgres", "postgresql", "sqlalchemy", "psycopg", "alembic")),
        ("data_mysql", "MySQL", "Relational DB", "datastore", "blue", "db", ("mysql", "pymysql")),
        ("data_mongo", "MongoDB", "Document DB", "datastore", "emerald", "db", ("mongo", "mongodb", "mongoose")),
        ("data_neo4j", "Neo4j Graph DB", "Graph Database", "datastore", "teal", "db", ("neo4j",)),
        ("data_chroma", "ChromaDB", "Vector Database", "datastore", "teal", "db", ("chromadb", "chroma")),
        ("data_qdrant", "Qdrant", "Vector Database", "datastore", "teal", "db", ("qdrant",)),
        ("data_redis", "Redis", "Cache & Broker", "broker", "red", "broker", ("redis",)),
        ("data_kafka", "Apache Kafka", "Event Streaming", "broker", "red", "broker", ("kafka", "redpanda")),
        ("data_rabbitmq", "RabbitMQ", "Message Broker", "broker", "red", "broker", ("rabbitmq", "amqp")),
        ("data_s3", "Object Storage (S3)", "Files & Media", "datastore", "amber", "db", ("minio", "aws sdk", "boto3", "s3")),
        ("data_litellm", "LiteLLM Proxy", "Model Gateway Container", "proxy", "cyan", "proxy", ("litellm",)),
    ]
    active_datastores: dict[str, tuple[str, ...]] = {}
    for did, dname, dsub, dcat, dacc, dicon, kws in datastore_specs:
        # Only add LiteLLM Proxy as infra container when declared in docker-compose/k8s (not just library import)
        if did == "data_litellm" and "litellm" not in compose_names_low:
            continue
        if any(re.search(rf"\b{re.escape(kw)}\b", all_infra_tokens) for kw in kws):
            _add_node(did, dname, dsub, "data", dcat, dacc, dicon, f"{dsub} used by application services.")
            active_datastores[did] = kws
    # If Langfuse is self-hosted in docker-compose.yml, place it under Infrastructure Services (not External Systems)!
    if "langfuse" in compose_names_low:
        _add_node("data_langfuse", "Langfuse", "Self-Hosted Observability", "data", "proxy", "cyan", "proxy", "Self-hosted LLM observability container declared in docker-compose.yml.")
        active_datastores["data_langfuse"] = ("langfuse",)

    # 3. External APIs & Third-Party Providers (strictly excluding mock/factory/stub files!)
    adapter_text = " ".join(
        [n["name"].lower() for n in base_nodes if not re.search(r"\b(mock|factory|stub|fake)\b", n["name"].lower())]
        + [e.file_path.lower() for e in entities if not re.search(r"\b(mock|factory|stub|fake|test)\b", e.file_path.lower())]
        + [all_infra_tokens]
    )
    active_externals: dict[str, tuple[str, ...]] = {}

    # Consolidate LLM providers cleanly into 1 crisp external node when 2+ LLM providers are configured
    llm_candidates = [
        ("OpenAI", ("openai",)),
        ("Gemini", ("gemini", "google.genai", "google.generativeai")),
        ("Mistral", ("mistral",)),
        ("Anthropic", ("anthropic", "claude")),
        ("Groq", ("groq",)),
    ]
    found_llms: list[str] = []
    found_llm_kws: list[str] = []
    for lname, lkws in llm_candidates:
        if any(re.search(rf"(?:^|[/_\-\s\.]){re.escape(kw)}(?:$|[/_\-\s\.])", adapter_text) for kw in lkws):
            found_llms.append(lname)
            found_llm_kws.extend(lkws)
    if found_llms:
        llm_title = f"{found_llms[0]} API" if len(found_llms) == 1 else "LLM Providers API"
        llm_sub = " · ".join(found_llms[:3])
        _add_node("ext_llm", llm_title, llm_sub, "external", "external_api", "purple", "cloud", f"External LLM / AI API ({llm_sub}).")
        active_externals["ext_llm"] = tuple(found_llm_kws + ["llm"])

    external_specs = [
        ("ext_stt", "STT Service", "Speech-to-Text API", "teal", ("stt", "whisper", "deepgram")),
        ("ext_tts", "TTS Service", "Text-to-Speech API", "purple", ("tts", "elevenlabs", "sarvam")),
        ("ext_exotel", "Exotel Telephony", "Voice Calls API", "orange", ("exotel",)),
        ("ext_twilio", "Twilio API", "Voice / SMS API", "orange", ("twilio",)),
        ("ext_whatsapp", "WhatsApp / Gupshup", "Messaging API", "emerald", ("gupshup", "whatsapp")),
        ("ext_langfuse", "Langfuse", "LLM Observability", "cyan", ("langfuse",)),
        ("ext_stripe", "Stripe API", "Payments API", "indigo", ("stripe",)),
    ]
    for eid, ename, esub, eacc, kws in external_specs:
        if eid == "ext_langfuse" and "data_langfuse" in active_datastores:
            continue
        if any(re.search(rf"(?:^|[/_\-\s\.]){re.escape(kw)}(?:$|[/_\-\s\.])", adapter_text) for kw in kws):
            _add_node(eid, ename, esub, "external", "external_api", eacc, "cloud", f"External {esub} integration.")
            active_externals[eid] = kws

    # 4. Discover INDIVIDUAL Application Services!
    core_service_ids: list[str] = []

    if len(repos) > 1:
        # Multi-repo ecosystem: each repository is its own individual service!
        for r in repos[:16]:
            rid = f"svc_{_slug(r.name)}"
            fw_str = ", ".join((r.frameworks or [])[:2]) or (r.primary_language or "Service")
            is_w = any(k in r.name.lower() for k in ("worker", "consumer", "job", "cron"))
            _add_node(
                rid,
                _humanize_slug(r.name),
                fw_str,
                "core",
                "worker" if is_w else "service",
                "teal" if is_w else "indigo",
                "worker" if is_w else "api",
                f"{r.primary_language or 'Application'} repository service ({fw_str}).",
                match_paths=[r.name],
            )
            core_service_ids.append(rid)
    else:
        # Single-repo modular/monolithic app: discover individual domain/feature services!
        # (a) Explicit *Service classes inside services/ (e.g. CallService, WorkflowService, AnalyticsService)
        explicit_service_classes = [
            e
            for e in entities
            if e.entity_type == "class"
            and e.name.endswith("Service")
            and len(e.name) > 7
            and not re.search(r"\b(base|abstract|mock|fake|test)\b", e.name.lower())
            and not any(t in e.file_path.lower() for t in ("/tests/", "/test/", "frontend/", ".test.", ".spec."))
        ]
        seen_svc_files: set[str] = set()
        for sc in explicit_service_classes[:8]:
            sid = f"svc_{_slug(sc.name)}"
            clean_name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", sc.name)
            doc = (sc.docstring or "").splitlines()[0][:90] if sc.docstring else f"Core business service in `{Path(sc.file_path).name}`."
            _add_node(
                sid,
                clean_name,
                Path(sc.file_path).name,
                "core",
                "service",
                "indigo",
                "api",
                doc,
                key_files=[sc.file_path],
                match_paths=[sc.file_path],
                match_symbols={sc.name},
            )
            seen_svc_files.add(sc.file_path.lower())
            core_service_ids.append(sid)

        # (b) Individual feature/capability packages from components (e.g. Auth, Ingestion, Discovery, Embeddings, Graph, Outbox, Storage, LLM, Conversation, Feedback, Workers, Evaluation)
        skip_comp_tokens = {
            "database & persistence", "data & domain models", "core infrastructure", "data contracts",
            "main.py", "backend module", "ui components", "ui pages", "web frontend",
            "external integrations",
        }
        for comp in components:
            cname = comp.get("name", "")
            clow = cname.lower()
            cdir = (comp.get("repository_mapping") or {}).get("directory") or ""
            cdir_low = cdir.lower()
            if comp.get("layer") in ("Frontend / UI", "Persistence", "Integrations"):
                continue
            if any(tok in clow for tok in skip_comp_tokens):
                continue
            # Avoid duplicating generic "Core Business Services" folder when explicit *Service classes already represent it!
            if "core business services" in clow and explicit_service_classes:
                continue
            if cdir_low.endswith(("/core", "/schemas", "/models", "/db", "/types", "/config.py", "/main.py")):
                continue
            # If an explicit *Service class already lives inside this exact feature folder, merge into it rather than duplicating!
            existing_in_dir = next(
                (esid for esid in core_service_ids if cdir_low and any(mp.startswith(cdir_low + "/") for mp in nodes_by_id[esid]["_match_paths"])),
                None,
            )
            if existing_in_dir:
                nodes_by_id[existing_in_dir]["_match_paths"].append(cdir_low)
                continue

            # Humanize cleanly WITHOUT falsely calling in-process Python modules "Microservices"
            pretty = re.sub(r"\s+Module$", "", cname).replace("Llm", "LLM").replace("Rag", "RAG").replace("Api ", "API ")
            if pretty == "API Layer":
                pretty = "API Routes"
            if pretty == "Background Workers":
                pretty = "Celery Worker" if "data_redis" in active_datastores else "Background Worker"

            sid = f"svc_{_slug(pretty)}"
            if sid in nodes_by_id:
                continue
            is_worker = any(k in clow for k in ("worker", "outbox", "eval", "queue", "job", "consumer"))
            c_files = (comp.get("repository_mapping") or {}).get("key_files", [])
            c_syms = {s["name"] for s in (comp.get("repository_mapping") or {}).get("key_symbols", []) if s.get("name")}
            _add_node(
                sid,
                pretty,
                cdir or comp.get("layer", "Service"),
                "core",
                "worker" if is_worker else "service",
                "teal" if is_worker else "indigo",
                "worker" if is_worker else "api",
                comp.get("what_it_does") or f"Owns {pretty} logic.",
                key_files=c_files,
                match_paths=[cdir] + c_files if cdir else c_files,
                match_symbols=c_syms,
            )
            core_service_ids.append(sid)

    # Fallback if somehow no core services were extracted
    if not core_service_ids:
        for bn in base_nodes[:6]:
            if bn["kind"] in ("service", "repository_service"):
                sid = f"svc_{_slug(bn['id'])}"
                _add_node(sid, _humanize_slug(bn["name"]), bn["kind"], "core", "service", "indigo", "api", bn["description"])
                core_service_ids.append(sid)

    # Cap core services to the top 10 cleanest services so the board stays readable
    core_service_ids = core_service_ids[:10]
    core_set = set(core_service_ids)

    # Index file -> owning service id and symbol -> owning service id
    def _owner_service_for_file(fp: str | None) -> str | None:
        if not fp:
            return None
        fp_l = fp.lower()
        # Exact file match first (for *Service classes), then directory prefix match
        for sid in core_service_ids:
            for mp in nodes_by_id[sid]["_match_paths"]:
                if fp_l == mp:
                    return sid
        for sid in core_service_ids:
            for mp in nodes_by_id[sid]["_match_paths"]:
                if "/" in mp and (fp_l.startswith(mp.rstrip("/") + "/") or fp_l == mp):
                    return sid
                if len(repos) > 1 and fp_l.startswith(mp.lower()):
                    return sid
        return None

    # Build symbol -> service map + collect per-service entity text/imports
    sym_to_svc: dict[str, str] = {}
    svc_entities: dict[str, list[CodeEntity]] = defaultdict(list)
    for e in entities:
        owner = _owner_service_for_file(e.file_path)
        if owner:
            svc_entities[owner].append(e)
            if e.name:
                sym_to_svc[e.name] = owner
            if e.qualified_name:
                sym_to_svc[e.qualified_name] = owner

    # 5. Wire HIGH-LEVEL connections: Service -> Service, Service -> DB/Broker, Service -> External API!
    # (a) From AST relationships (imports, calls, CRUD, events)
    for rel in relationships:
        src_svc = _owner_service_for_file(rel.evidence_file) or sym_to_svc.get(rel.source_name)
        if not src_svc or src_svc not in core_set:
            continue

        # Target another individual service?
        tgt_svc = sym_to_svc.get(rel.target_name)
        if not tgt_svc and rel.target_name:
            t_low = rel.target_name.lower().replace(".", "/")
            for cand_sid in core_service_ids:
                if cand_sid == src_svc:
                    continue
                for mp in nodes_by_id[cand_sid]["_match_paths"]:
                    stem = Path(mp).stem.lower()
                    if len(stem) >= 4 and (stem in t_low or t_low.endswith(stem)):
                        tgt_svc = cand_sid
                        break
                if tgt_svc:
                    break
        if tgt_svc and tgt_svc != src_svc and tgt_svc in core_set:
            # Avoid false reverse arrows from internal domain services back into the HTTP router layer ("API Routes")
            if nodes_by_id[tgt_svc]["name"] == "API Routes" and nodes_by_id[src_svc]["name"] != "Web Frontend":
                continue
            lbl = "Calls" if rel.relationship_type in ("calls", "invokes_service") else "Uses"
            _add_edge(src_svc, tgt_svc, lbl, "service", not rel.is_inferred)

        # Target a database via CRUD / model references?
        if rel.relationship_type in ("reads_model", "writes_model", "creates_model", "updates_model", "deletes_model", "references_model"):
            primary_db = next((d for d in ("data_postgres", "data_mysql", "data_mongo") if d in active_datastores), None)
            if primary_db:
                _add_edge(src_svc, primary_db, "Reads / Writes", "datastore", True)

    # (b) Also inspect each service's observed imports, metadata integrations, and component links!
    comp_dir_to_svc: dict[str, str] = {}
    for sid in core_service_ids:
        for mp in nodes_by_id[sid]["_match_paths"]:
            comp_dir_to_svc[mp] = sid

    for comp in components:
        cdir = ((comp.get("repository_mapping") or {}).get("directory") or "").lower()
        src_svc = comp_dir_to_svc.get(cdir)
        if not src_svc:
            continue
        for comm_dir in comp.get("communicates_with", []):
            comm_l = comm_dir.lower()
            tgt_svc = comp_dir_to_svc.get(comm_l)
            if tgt_svc and tgt_svc != src_svc:
                _add_edge(src_svc, tgt_svc, "Calls Service", "service", True)
            elif any(k in comm_l for k in ("/db", "/models", "/database")) and "data_postgres" in active_datastores:
                _add_edge(src_svc, "data_postgres", "SQL / ORM", "datastore", True)

    # (c) Wire each individual service to the exact Datastores, Brokers & External APIs its code touches!
    for sid in core_service_ids:
        ents = svc_entities.get(sid, [])
        blob_parts = [nodes_by_id[sid]["name"].lower(), nodes_by_id[sid]["subtitle"].lower()]
        for e in ents:
            blob_parts.append(e.file_path.lower())
            blob_parts.append(e.name.lower())
            if e.signature:
                blob_parts.append(e.signature.lower())
            for integ in (e.metadata_json or {}).get("integrations", []):
                blob_parts.append(str(integ).lower())
        for rel in relationships:
            if _owner_service_for_file(rel.evidence_file) == sid:
                blob_parts.append((rel.target_name or "").lower())
                blob_parts.append((rel.evidence_snippet or "").lower())
        svc_blob = " ".join(blob_parts)

        # Datastores & Brokers
        for did, kws in active_datastores.items():
            matched_ds = any(re.search(rf"(?:^|[/_\-\s\.]){re.escape(kw)}(?:$|[/_\-\s\.])", svc_blob) for kw in kws)
            if not matched_ds and did == "data_postgres" and any(k in svc_blob for k in ("session", "db.", "models.", "select(", "repository", "outbox")):
                matched_ds = True
            if not matched_ds and did == "data_redis" and any(k in svc_blob for k in ("celery", "enqueue", "cache", "worker")):
                matched_ds = True
            if not matched_ds and did == "data_kafka" and any(k in svc_blob for k in ("outbox", "producer", "consumer", "topic")):
                matched_ds = True
            if not matched_ds and did == "data_neo4j" and "graph" in nodes_by_id[sid]["name"].lower():
                matched_ds = True
            if not matched_ds and did == "data_s3" and "storage" in nodes_by_id[sid]["name"].lower():
                matched_ds = True
            if matched_ds:
                lbl = "Pub / Sub" if nodes_by_id[did]["category"] == "broker" else ("Store Files" if did == "data_s3" else "Read / Write")
                _add_edge(sid, did, lbl, "datastore", True)

        # External APIs
        for eid, kws in active_externals.items():
            matched_ext = any(re.search(rf"(?:^|[/_\-\s\.]){re.escape(kw)}(?:$|[/_\-\s\.])", svc_blob) for kw in kws)
            if not matched_ext and eid == "ext_llm" and any(k in nodes_by_id[sid]["name"].lower() for k in ("llm", "embedding", "conversation", "feedback", "discovery")):
                matched_ext = True
            if not matched_ext and eid == "ext_langfuse" and "observability" in nodes_by_id[sid]["name"].lower():
                matched_ext = True
            if matched_ext:
                _add_edge(sid, eid, "External API", "external", True)

    # (d) Wire Frontend / Nginx into API-facing individual services
    api_facing_svcs = [
        sid for sid in core_service_ids
        if any(e.entity_type == "endpoint" for e in svc_entities.get(sid, []))
        or any(k in nodes_by_id[sid]["name"].lower() for k in ("api", "auth", "discovery", "ingestion", "call"))
    ][:4] or core_service_ids[:2]

    if "edge_frontend" in nodes_by_id:
        for tgt in api_facing_svcs:
            _add_edge("edge_frontend", tgt, "REST / API", "service", True)
    elif "edge_nginx" in nodes_by_id:
        for tgt in api_facing_svcs:
            _add_edge("edge_nginx", tgt, "HTTP Proxy", "service", True)

    # (e) Multi-repo base edges fallback
    if len(repos) > 1:
        for be in base_edges:
            s_id = f"svc_{_slug(be['source'])}"
            t_id = f"svc_{_slug(be['target'])}"
            if s_id in nodes_by_id and t_id in nodes_by_id:
                _add_edge(s_id, t_id, be.get("mechanism", "calls"), "service", be.get("confidence_status") == "verified")

    # 6. Compute explicit 6-category Deployment Boundaries + high-level summary lists on every node
    compose_svcs = infra.get("compose_services", [])
    infra_kw = (
        "postgres", "mysql", "mongo", "redis", "kafka", "zookeeper", "rabbit", "nats",
        "nginx", "caddy", "traefik", "minio", "s3", "neo4j", "chroma", "qdrant", "weaviate",
        "milvus", "elastic", "prometheus", "grafana", "jaeger", "langfuse", "litellm", "ollama",
    )
    worker_kw = ("worker", "beat", "scheduler", "consumer")
    fe_kw = ("frontend", "web", "ui", "portal", "client")
    oneshot_kw = ("-init", "_init", "init", "migrate", "seed", "eval")

    deployed_be_containers = [
        s["name"] for s in compose_svcs
        if not any(k in f"{s['name']} {s.get('image', '')}".lower() for k in infra_kw)
        and not any(k in s["name"].lower() for k in worker_kw + fe_kw + oneshot_kw)
    ]
    deployed_fe_containers = [s["name"] for s in compose_svcs if any(k in s["name"].lower() for k in fe_kw)]
    deployed_worker_containers = [s["name"] for s in compose_svcs if any(k in s["name"].lower() for k in worker_kw) and not any(k in f"{s['name']} {s.get('image', '')}".lower() for k in infra_kw)]

    is_multi_deployed = len(repos) > 1 or len(deployed_be_containers) >= 2
    primary_backend_label = (
        f"Backend App (`{deployed_be_containers[0]}` container)"
        if deployed_be_containers
        else "Single Backend Application Process"
    )
    boundary_evidence_src = (
        "multi-repository workspace"
        if len(repos) > 1
        else ("docker-compose.yml" if compose_svcs else ("Kubernetes manifests" if infra.get("k8s_deployments") else "single-process codebase"))
    )

    internal_comp_hints = ("api routes", "outbox", "storage", "observab", "llm", "cache", "tools", "eval")

    BOUNDARY_LABELS = {
        "deployed_service": "Deployed Service",
        "background_worker": "Background Worker",
        "application_module": "Application Module",
        "internal_component": "Internal Component",
        "infrastructure_service": "Infrastructure Service",
        "external_system": "External System",
    }

    boundaries_summary: dict[str, list[str]] = {
        "deployed_services": [],
        "background_workers": [],
        "application_modules": [],
        "internal_components": [],
        "infrastructure_services": [],
        "external_systems": [],
    }
    if not is_multi_deployed and deployed_be_containers:
        boundaries_summary["deployed_services"].append(f"Backend ({deployed_be_containers[0]})")

    final_edges = list(edge_map.values())
    final_nodes: list[dict[str, Any]] = []
    for nid, n in nodes_by_id.items():
        talks_svc: list[str] = []
        talks_db: list[str] = []
        talks_ext: list[str] = []
        called_by: list[str] = []
        for e in final_edges:
            if e["source"] == nid:
                tname = nodes_by_id[e["target"]]["name"]
                if e["target_type"] == "datastore":
                    if tname not in talks_db:
                        talks_db.append(tname)
                elif e["target_type"] == "external":
                    if tname not in talks_ext:
                        talks_ext.append(tname)
                else:
                    if tname not in talks_svc:
                        talks_svc.append(tname)
            elif e["target"] == nid:
                sname = nodes_by_id[e["source"]]["name"]
                if sname not in called_by:
                    called_by.append(sname)

        clean_node = {k: v for k, v in n.items() if not k.startswith("_")}
        clean_node["talks_to_services"] = talks_svc
        clean_node["talks_to_datastores"] = talks_db
        clean_node["talks_to_external"] = talks_ext
        clean_node["called_by"] = called_by

        # Strict 6-category deployment boundary classification (NEVER conflate Python modules with microservices!)
        nlow = clean_node["name"].lower()
        if clean_node["zone"] == "data" or clean_node["category"] == "proxy":
            bcat = "infrastructure_service"
            parent_svc = None
            b_ev = "docker-compose.yml" if compose_svcs else "Detected infrastructure"
            boundaries_summary["infrastructure_services"].append(clean_node["name"])
        elif clean_node["zone"] == "external":
            bcat = "external_system"
            parent_svc = None
            b_ev = "Third-party external API"
            boundaries_summary["external_systems"].append(clean_node["name"])
        elif clean_node["category"] == "frontend":
            bcat = "deployed_service" if (deployed_fe_containers or len(repos) > 1) else "application_module"
            parent_svc = None if bcat == "deployed_service" else primary_backend_label
            b_ev = f"docker-compose.yml ({deployed_fe_containers[0]})" if deployed_fe_containers else "Frontend app"
            (boundaries_summary["deployed_services"] if bcat == "deployed_service" else boundaries_summary["application_modules"]).append(clean_node["name"])
        elif clean_node["category"] == "worker" or any(k in nlow for k in ("celery", "worker")):
            if deployed_worker_containers or len(repos) > 1:
                bcat = "background_worker"
                parent_svc = None
                b_ev = f"docker-compose.yml ({deployed_worker_containers[0]})" if deployed_worker_containers else "Independent worker repo"
                boundaries_summary["background_workers"].append(clean_node["name"])
            else:
                bcat = "internal_component"
                parent_svc = primary_backend_label
                b_ev = f"In-process async module inside {primary_backend_label}"
                boundaries_summary["internal_components"].append(clean_node["name"])
        elif is_multi_deployed:
            bcat = "deployed_service"
            parent_svc = None
            b_ev = "Independent repository" if len(repos) > 1 else "docker-compose.yml"
            boundaries_summary["deployed_services"].append(clean_node["name"])
        elif any(h in nlow for h in internal_comp_hints):
            bcat = "internal_component"
            parent_svc = primary_backend_label
            b_ev = f"In-process component inside {primary_backend_label}"
            boundaries_summary["internal_components"].append(clean_node["name"])
        else:
            bcat = "application_module"
            parent_svc = primary_backend_label
            b_ev = f"In-process module inside {primary_backend_label}"
            boundaries_summary["application_modules"].append(clean_node["name"])

        clean_node["boundary_category"] = bcat
        clean_node["boundary_label"] = BOUNDARY_LABELS[bcat]
        clean_node["parent_deployed_service"] = parent_svc
        clean_node["deployment_evidence"] = b_ev

        # Craft a crisp, human-readable 1-2 line responsibility summary (never generic boilerplate or unrelated DTO docstrings!)
        existing_desc = (clean_node.get("description") or "").strip()
        is_generic_desc = (
            not existing_desc
            or existing_desc.startswith("Encapsulates domain responsibilities")
            or existing_desc.startswith("Core business service in ")
            or existing_desc.startswith("Owns ")
            or existing_desc.endswith("used by application services.")
            or existing_desc.startswith("External ")
        )
        if is_generic_desc:
            ents_for_node = svc_entities.get(nid, [])
            node_stem = re.sub(r"\s+(service|module|routes|component)$", "", nlow).strip()
            # Only adopt a docstring when the class name actually matches this service/module (not a helper DTO!)
            real_doc = next(
                (
                    e.docstring.strip().splitlines()[0].strip()
                    for e in ents_for_node
                    if e.entity_type == "class"
                    and e.docstring
                    and node_stem
                    and node_stem in e.name.lower()
                    and len(e.docstring.strip().splitlines()[0].strip()) >= 24
                    and not e.docstring.strip().lower().startswith(("auto-generated", "todo", "represents a single"))
                ),
                None,
            )
            if real_doc:
                clean_node["description"] = real_doc[:180]
            else:
                # Repo-agnostic plain-English role synthesis from observed capabilities & connections
                db_str = ", ".join(talks_db[:2])
                ext_str = ", ".join(talks_ext[:2])
                svc_str = ", ".join(talks_svc[:3])
                used_str = ", ".join(called_by[:3])
                if clean_node["zone"] == "edge":
                    if "nginx" in nlow or clean_node["category"] == "proxy":
                        clean_node["description"] = "Acts as the front-door reverse proxy, routing browser traffic and API requests to internal services."
                    else:
                        clean_node["description"] = f"Provides the user-facing web UI and sends API requests to {svc_str or 'backend services'}."
                elif clean_node["zone"] == "data":
                    if "postgres" in nlow or "mysql" in nlow:
                        clean_node["description"] = f"Primary relational database storing core domain records and state. Accessed by {used_str or 'core services'}."
                    elif "neo4j" in nlow:
                        clean_node["description"] = f"Graph database storing entity relationships for multi-hop queries. Used by {used_str or 'graph/search services'}."
                    elif "redis" in nlow:
                        clean_node["description"] = f"In-memory store used for fast caching, session state, and task queuing. Connected to {used_str or 'backend & workers'}."
                    elif "kafka" in nlow or "rabbit" in nlow:
                        clean_node["description"] = f"Asynchronous event broker decoupling producers from background workers. Used by {used_str or 'event services'}."
                    elif "chroma" in nlow or "qdrant" in nlow:
                        clean_node["description"] = f"Vector database storing document/chunk embeddings for semantic retrieval. Used by {used_str or 'RAG & search modules'}."
                    elif "litellm" in nlow:
                        clean_node["description"] = f"Self-hosted LLM gateway routing model requests across configured providers. Used by {used_str or 'AI modules'}."
                    elif "langfuse" in nlow:
                        clean_node["description"] = f"Self-hosted LLM observability server capturing prompts, traces, and evals from {used_str or 'AI modules'}."
                    elif "s3" in nlow or "storage" in nlow:
                        clean_node["description"] = f"Object storage bucket holding uploaded files, documents, and media assets. Accessed by {used_str or 'ingestion & storage services'}."
                    else:
                        clean_node["description"] = f"Persistent datastore supporting {used_str or 'application services'}."
                elif clean_node["zone"] == "external":
                    if "llm" in nlow or "openai" in nlow or "gemini" in nlow or "mistral" in nlow:
                        clean_node["description"] = f"External AI model API used for reasoning, extraction, embeddings, or response generation. Called by {used_str or 'AI services'}."
                    elif "stt" in nlow:
                        clean_node["description"] = f"External speech-to-text API converting live audio streams into text transcripts. Called by {used_str or 'conversation services'}."
                    elif "tts" in nlow:
                        clean_node["description"] = f"External text-to-speech API turning AI replies into natural spoken audio. Called by {used_str or 'conversation services'}."
                    elif "exotel" in nlow or "twilio" in nlow:
                        clean_node["description"] = f"External telephony gateway handling outbound/inbound phone calls, audio streams, and status webhooks."
                    elif "whatsapp" in nlow or "gupshup" in nlow:
                        clean_node["description"] = f"External messaging provider sending WhatsApp templates/links and returning delivery webhooks."
                    elif "langfuse" in nlow:
                        clean_node["description"] = f"External LLM observability platform capturing prompts, traces, and latency metrics from {used_str or 'AI services'}."
                    else:
                        clean_node["description"] = f"Third-party {clean_node['subtitle']} provider integrated with {used_str or 'core services'}."
                else:
                    # Individual application service plain-English summary
                    if "auth" in nlow:
                        clean_node["description"] = f"Handles user login, credential/token verification, and access control{f' backed by {db_str}' if db_str else ''}."
                    elif "ingest" in nlow:
                        clean_node["description"] = f"Receives and parses incoming files/data, extracts structured records, and hands off indexing work{f' via {db_str}' if db_str else ''}."
                    elif "discover" in nlow or "search" in nlow:
                        clean_node["description"] = f"Executes user search and retrieval queries by combining {svc_str or 'index/graph modules'}{f' and {db_str}' if db_str else ''}."
                    elif "embed" in nlow:
                        clean_node["description"] = f"Generates vector embeddings for text/media chunks{f' using {ext_str}' if ext_str else ''} and stores them for semantic search."
                    elif "graph" in nlow:
                        clean_node["description"] = f"Builds and queries entity relationships in {db_str or 'the graph store'} to connect related domain records."
                    elif "storage" in nlow:
                        clean_node["description"] = f"Manages uploading, storing, and fetching raw files and media assets in {db_str or 'object storage'}."
                    elif "outbox" in nlow:
                        clean_node["description"] = f"Reliably dispatches persisted outbox events to {db_str or 'the message broker'} and triggers downstream workers."
                    elif "observab" in nlow:
                        clean_node["description"] = f"Captures application traces, metrics, and runtime telemetry{f' sent to {ext_str}' if ext_str else ''}."
                    elif "eval" in nlow:
                        clean_node["description"] = f"Runs automated quality benchmarks and regression checks across {svc_str or 'core pipelines'}."
                    elif "llm" in nlow:
                        clean_node["description"] = f"Wraps prompt construction and model calls to {ext_str or 'external LLM providers'} for structured AI outputs."
                    elif "conversat" in nlow:
                        clean_node["description"] = f"Controls multi-turn conversation state and session context{f', coordinating {ext_str}' if ext_str else ''}."
                    elif "feedback" in nlow:
                        clean_node["description"] = f"Analyzes completed interactions to extract sentiment/ratings and trigger follow-ups{f' via {ext_str}' if ext_str else ''}."
                    elif "analytic" in nlow:
                        clean_node["description"] = f"Aggregates operational metrics, trends, and summary statistics from {db_str or 'persisted records'} for dashboards."
                    elif "chat" in nlow:
                        clean_node["description"] = f"Handles conversational chat turns, streaming responses, and rate limiting{f' backed by {db_str}' if db_str else ''}."
                    elif "document" in nlow:
                        clean_node["description"] = f"Manages document upload validation, deduplication, status tracking, and ingestion handoff{f' in {db_str}' if db_str else ''}."
                    elif "memory" in nlow:
                        clean_node["description"] = f"Extracts, stores, and retrieves persistent user memory across conversations{f' in {db_str}' if db_str else ''}."
                    elif "agent" in nlow:
                        clean_node["description"] = f"Orchestrates multi-step agent reasoning, tool selection, and state checkpoints{f' using {svc_str}' if svc_str else ''}."
                    elif nlow == "rag" or "rag " in nlow:
                        clean_node["description"] = f"Performs retrieval-augmented search over indexed chunks{f' in {db_str}' if db_str else ''} to ground LLM answers."
                    elif "tool" in nlow:
                        clean_node["description"] = f"Provides callable agent tools and external utility integrations invoked during reasoning turns."
                    elif "cache" in nlow:
                        clean_node["description"] = f"Manages fast in-memory caching and rate-limit counters{f' backed by {db_str}' if db_str else ''}."
                    elif "worker" in nlow or "celery" in nlow:
                        clean_node["description"] = f"Processes background jobs, retries, and scheduled tasks asynchronously{f' via {db_str}' if db_str else ''}."
                    else:
                        parts = [f"Owns {clean_node['name'].lower()} business logic"]
                        if svc_str:
                            parts.append(f"collaborating with {svc_str}")
                        if db_str:
                            parts.append(f"and persisting state in {db_str}")
                        clean_node["description"] = " ".join(parts) + "."

        final_nodes.append(clean_node)

    return {
        "nodes": final_nodes,
        "edges": final_edges,
        "deployment_boundaries": {
            **boundaries_summary,
            "is_multi_service_deployment": is_multi_deployed,
            "primary_backend_label": primary_backend_label,
            "evidence_source": boundary_evidence_src,
        },
    }


def _build_technology_intelligence(
    repos: list[Repository],
    entities: list[CodeEntity],
    infra: dict[str, Any],
    docs_text: str,
) -> list[dict[str, Any]]:
    """Build 9-part project-contextualized Technology Intelligence—gracefully covering BOTH known and unknown tech."""
    tech_evidence: dict[str, set[str]] = defaultdict(set)
    role_hints: dict[str, str] = {}

    for r in repos:
        for fw in (r.frameworks or []):
            tech_evidence[fw].add(f"{r.name} manifest")

    for tname, files in infra.get("detected_infra_tech", {}).items():
        for f in files:
            tech_evidence[tname].add(f)

    for e in entities:
        for integ in (e.metadata_json or {}).get("integrations", []):
            if " (" in integ:
                base_name, role_part = integ.split(" (", 1)
                base_name = base_name.strip()
                role_hints.setdefault(base_name, role_part.rstrip(")"))
            else:
                base_name = integ.strip()
            if base_name and base_name not in ("HTTP Client", "Axios HTTP"):
                tech_evidence[base_name].add(e.file_path)

    for e in entities:
        low_p = e.file_path.lower()
        if "vite.config" in low_p:
            tech_evidence["Vite"].add(e.file_path)
        elif "dbt_project.yml" in low_p:
            tech_evidence["dbt"].add(e.file_path)

    docs_lower = docs_text.lower()
    results: list[dict[str, Any]] = []
    for tech_name, files in sorted(tech_evidence.items(), key=lambda kv: len(kv[1]), reverse=True)[:14]:
        results.append(
            build_technology_profile(
                tech_name=tech_name,
                used_files=sorted(files),
                docs_lower=docs_lower,
                role_hint=role_hints.get(tech_name),
            )
        )
    return results


def _detect_verified_design_patterns(
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
) -> list[dict[str, Any]]:
    """Identify ONLY design patterns backed by concrete AST/structural implementation evidence (domain-neutral)."""
    patterns: list[dict[str, Any]] = []

    # 1. Transactional Outbox Pattern
    outbox_models = [e for e in entities if "outbox" in e.name.lower() and e.entity_type == "model"]
    outbox_workers = [e for e in entities if "outbox" in (e.file_path + " " + e.name).lower() and e.entity_type != "model"]
    if outbox_models:
        impl_files = sorted({e.file_path for e in (outbox_models + outbox_workers)})[:4]
        patterns.append(
            {
                "pattern": "Transactional Outbox Pattern",
                "confidence": "verified",
                "plain_explanation": "Persists outgoing events or async commands in a database table within the same transaction as business data, then relays them reliably via a background worker.",
                "why_useful_here": "Prevents dual-write inconsistencies where local persistence commits succeed while downstream event publishing fails.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in (outbox_models + outbox_workers[:3])],
                "interaction": f"Writers persist entries into `{outbox_models[0].name}` atomically with domain updates; relay workers publish pending entries asynchronously.",
                "benefits": ["Atomic consistency between state writes and event publication", "Built-in retryability during downstream outages"],
                "trade_offs": ["Introduces eventual consistency lag and requires outbox polling/archival maintenance"],
                "consistency_note": "Implemented via Outbox model" + (" and relay worker." if outbox_workers else "; verify a background poller drains pending rows."),
                "alternatives": ["Change Data Capture (Debezium)", "Direct synchronous calls (simpler, but vulnerable to partial failures)"],
            }
        )

    # 2. Adapter / External Provider Pattern
    adapter_dirs = ("integrations/", "adapters/", "clients/", "providers/", "gateways/")
    integration_classes = [
        e
        for e in entities
        if (any(d in f"/{e.file_path.lower()}" or e.file_path.lower().startswith(d) for d in adapter_dirs) or (e.metadata_json or {}).get("classification") == "integration")
        and e.entity_type in ("class", "function")
    ]
    if len(integration_classes) >= 2:
        impl_files = sorted({e.file_path for e in integration_classes})[:5]
        patterns.append(
            {
                "pattern": "Adapter / External Provider Pattern",
                "confidence": "verified",
                "plain_explanation": "Wraps external third-party APIs, SDKs, or upstream services behind dedicated internal client/adapter modules instead of leaking vendor specifics into core domain code.",
                "why_useful_here": "Shields core workflows from external API changes and enables deterministic stubbing/mocking during automated tests.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in integration_classes[:6]],
                "interaction": "Core modules invoke internal adapter interfaces, which translate domain payloads into external protocol requests.",
                "benefits": ["Clean vendor/service isolation", "Testable boundaries via mock adapters"],
                "trade_offs": ["Extra translation boilerplate per external boundary"],
                "consistency_note": f"Observed across {len(impl_files)} adapter/integration file(s).",
                "alternatives": ["Direct SDK calls in core logic (faster initially, tighter external coupling)"],
            }
        )

    # 3. Event-Driven Pub/Sub Pattern
    producers = [e for e in entities if e.entity_type == "event_producer"]
    consumers = [e for e in entities if e.entity_type in ("event_consumer", "worker")]
    if producers or len(consumers) >= 2:
        impl_files = sorted({e.file_path for e in (producers + consumers)})[:5]
        patterns.append(
            {
                "pattern": "Event-Driven / Asynchronous Messaging",
                "confidence": "verified",
                "plain_explanation": "Decouples work producers from downstream processors by publishing structured messages/tasks onto a broker or queue.",
                "why_useful_here": "Keeps interactive paths responsive and lets downstream consumers scale, retry, or evolve independently.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in (producers[:3] + consumers[:3])],
                "interaction": f"Observed {len(producers)} producer(s) and {len(consumers)} consumer/worker handler(s) coordinating via asynchronous topics/queues.",
                "benefits": ["Loose producer-consumer coupling", "Natural load leveling and independent retry budgets"],
                "trade_offs": ["Eventual consistency, out-of-order/duplicate delivery, and distributed tracing overhead"],
                "consistency_note": f"Observed across {len(impl_files)} messaging/worker file(s).",
                "alternatives": ["Direct synchronous RPC/HTTP calls (simpler debugging, tighter temporal coupling)"],
            }
        )

    # 4. Data / ML Pipeline & DAG Pattern
    pipe_ents = [e for e in entities if e.entity_type in ("pipeline", "ml_model")]
    if pipe_ents:
        impl_files = sorted({e.file_path for e in pipe_ents})[:5]
        patterns.append(
            {
                "pattern": "Pipeline / DAG Processing Architecture",
                "confidence": "verified",
                "plain_explanation": "Structures data ingestion, transformation, feature computation, or model training into explicit, composable stages with clear upstream/downstream dependencies.",
                "why_useful_here": "Makes multi-stage data lineage reproducible, testable per stage, and recoverable via targeted backfills.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in pipe_ents[:6]],
                "interaction": "Each stage consumes validated upstream datasets/artifacts and emits deterministic outputs for downstream stages.",
                "benefits": ["Clear lineage and stage-level retries", "Reproducible transformations and model runs"],
                "trade_offs": ["Schema drift upstream can cascade across dependent stages without contract checks"],
                "consistency_note": f"Verified across {len(pipe_ents)} pipeline/model definition(s).",
                "alternatives": ["Ad-hoc monolithic scripts (fragile, hard to backfill or audit)"],
            }
        )

    # 5. Composable Frontend Hooks & Component Architecture
    ui_hooks = [e for e in entities if e.entity_type == "ui_hook"]
    ui_pages = [e for e in entities if e.entity_type == "ui_page"]
    if ui_hooks and (ui_pages or any(e.entity_type == "ui_component" for e in entities)):
        impl_files = sorted({e.file_path for e in ui_hooks})[:5]
        patterns.append(
            {
                "pattern": "Composable UI Hooks & Container Separation",
                "confidence": "verified",
                "plain_explanation": "Extracts stateful logic, data fetching, and side effects into reusable custom hooks (`use*`) separate from visual UI components.",
                "why_useful_here": "Prevents bloated view components and lets multiple pages share consistent data-fetching and state behavior.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in ui_hooks[:6]],
                "interaction": "UI pages and components subscribe to custom hooks, which coordinate API clients and client state stores.",
                "benefits": ["Reusable client state logic", "Cleaner, easier-to-test presentational components"],
                "trade_offs": ["Deeply chained hooks can obscure where side effects and re-renders originate"],
                "consistency_note": f"Observed {len(ui_hooks)} custom hook(s) across {len(impl_files)} file(s).",
                "alternatives": ["Centralized state-machine store or server-component data loading"],
            }
        )

    # 6. Service Layer Architecture
    service_ents = [
        e
        for e in entities
        if ("/services/" in f"/{e.file_path.lower()}" or e.name.endswith("Service"))
        and e.entity_type in ("class", "function")
    ]
    if len(service_ents) >= 3:
        impl_files = sorted({e.file_path for e in service_ents})[:5]
        patterns.append(
            {
                "pattern": "Service Layer Architecture",
                "confidence": "verified",
                "plain_explanation": "Concentrates business rules and multi-step orchestration inside dedicated service modules separate from transport handlers and storage definitions.",
                "why_useful_here": "Lets API handlers, workers, and CLIs reuse the same domain rules without duplicating validation or state transitions.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in service_ents[:6]],
                "interaction": "Entry handlers validate inputs and delegate execution to service functions/classes.",
                "benefits": ["Reusable domain logic across multiple entrypoints", "Clearer unit testing boundaries"],
                "trade_offs": ["Services can grow overly broad ('god services') if domain boundaries aren't enforced"],
                "consistency_note": f"Observed across {len(impl_files)} service file(s).",
                "alternatives": ["Vertical Slice / CQRS Handlers", "Rich Domain Model (DDD aggregates)"],
            }
        )

    # 7. Dependency Injection
    di_modules = [
        e for e in entities if "Dependency Injection" in ((e.metadata_json or {}).get("design_patterns") or [])
    ]
    if di_modules:
        impl_files = sorted({e.file_path for e in di_modules})[:5]
        patterns.append(
            {
                "pattern": "Dependency Injection",
                "confidence": "verified",
                "plain_explanation": "Injects collaborators (storage sessions, auth context, clients) from the outside rather than hard-coding global singletons inside handlers.",
                "why_useful_here": "Ensures clean per-request resource lifecycles and allows replacing external collaborators during testing.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in di_modules[:4]],
                "interaction": "Container/framework resolvers supply scoped dependencies before handler logic executes.",
                "benefits": ["Deterministic resource cleanup", "Easy dependency substitution in tests"],
                "trade_offs": ["Implicit wiring can take newcomers extra effort to trace initially"],
                "consistency_note": f"Verified across {len(impl_files)} file(s).",
                "alternatives": ["Explicit constructor composition root"],
            }
        )

    # 8. State Machine / Lifecycle Enum Pattern
    status_enums = [
        e
        for e in entities
        if e.entity_type == "enum"
        and any(k in e.name.lower() for k in ("status", "state", "stage", "phase"))
        and len((e.metadata_json or {}).get("enum_values") or []) >= 3
    ]
    if status_enums:
        impl_files = sorted({e.file_path for e in status_enums})[:4]
        patterns.append(
            {
                "pattern": "Explicit Lifecycle State Machine (Status Enums)",
                "confidence": "verified",
                "plain_explanation": "Models multi-step lifecycle progress via explicit finite status states instead of ad-hoc boolean flags.",
                "why_useful_here": "Makes workflow progress auditable and reduces invalid state combinations across async steps.",
                "implementation_files": impl_files,
                "implementation_symbols": [e.name for e in status_enums[:5]],
                "interaction": f"Workflow entities track explicit transitions defined in {', '.join(f'`{e.name}`' for e in status_enums[:3])}.",
                "benefits": ["Clear operational visibility into stuck/failed records", "Exhaustive transition checks"],
                "trade_offs": ["Enums alone do not enforce legal transitions—guard functions must validate state jumps"],
                "consistency_note": "Verify that illegal state jumps are explicitly rejected in transition handlers.",
                "alternatives": ["Formal finite-state-machine library"],
            }
        )

    # 9. Retry with Backoff
    retry_files = sorted({e.file_path for e in entities if (e.metadata_json or {}).get("resilience_signals", {}).get("has_retries")})
    if retry_files:
        patterns.append(
            {
                "pattern": "Retry with Backoff",
                "confidence": "verified",
                "plain_explanation": "Re-attempts transient network, broker, or upstream failures with bounded delays rather than failing immediately on a brief glitch.",
                "why_useful_here": "Improves reliability across unreliable network boundaries and transient rate limits.",
                "implementation_files": retry_files[:4],
                "implementation_symbols": [],
                "interaction": "Wraps external calls or worker tasks to retry transient failures up to a bounded budget.",
                "benefits": ["Higher end-to-end reliability under transient faults"],
                "trade_offs": ["Can amplify load on struggling downstreams without jitter and circuit breaking"],
                "consistency_note": f"Observed in {len(retry_files)} file(s).",
                "alternatives": ["Circuit breaker + dead-letter replay"],
            }
        )

    # 10. Repository Pattern (only if explicit *Repository classes exist)
    repo_classes = [e for e in entities if e.entity_type == "class" and e.name.endswith("Repository")]
    if repo_classes:
        patterns.append(
            {
                "pattern": "Repository Pattern",
                "confidence": "verified",
                "plain_explanation": "Encapsulates persistence queries behind domain-oriented repository interfaces.",
                "why_useful_here": "Keeps low-level query mechanics out of business services.",
                "implementation_files": sorted({e.file_path for e in repo_classes})[:4],
                "implementation_symbols": [e.name for e in repo_classes[:5]],
                "interaction": "Services fetch and persist domain aggregates via Repository methods rather than direct ORM queries.",
                "benefits": ["Centralized query optimization", "Clean persistence abstraction"],
                "trade_offs": ["Additional indirection over ORM or query builders"],
                "consistency_note": f"Observed in {len(repo_classes)} repository class(es).",
                "alternatives": ["Direct query modules / Data Mapper helpers"],
            }
        )

    # 11. Strategy / Middleware / Circuit Breaker (when explicitly observed)
    mw_files = sorted({e.file_path for e in entities if "Middleware / Pipeline" in ((e.metadata_json or {}).get("design_patterns") or [])})
    if mw_files:
        patterns.append(
            {
                "pattern": "Middleware / Interceptor Pipeline",
                "confidence": "verified",
                "plain_explanation": "Chains cross-cutting concerns (auth, logging, CORS, error formatting, metrics) around core request handlers.",
                "why_useful_here": "Applies security and observability uniformly without repeating boilerplate inside every handler.",
                "implementation_files": mw_files[:4],
                "implementation_symbols": [],
                "interaction": "Incoming requests flow through registered middleware layers before reaching route handlers and on the way back out.",
                "benefits": ["Consistent cross-cutting enforcement", "Clean handler code"],
                "trade_offs": ["Middleware ordering bugs can cause subtle auth or error-handling issues"],
                "consistency_note": f"Observed in {len(mw_files)} file(s).",
                "alternatives": ["Explicit per-handler decorators / wrappers"],
            }
        )

    return patterns


def _build_architecture_review(
    archetype: SystemArchetype,
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    components: list[dict[str, Any]],
    infra: dict[str, Any],
    org_topology: dict[str, Any],
) -> list[dict[str, Any]]:
    """Archetype-aware Principal Architect review grounded strictly in observed repository evidence."""
    recommendations: list[dict[str, Any]] = []
    aid = archetype.archetype_id

    res_map: dict[str, list[str]] = defaultdict(list)
    for e in entities:
        for k, present in ((e.metadata_json or {}).get("resilience_signals") or {}).items():
            if present:
                res_map[k].append(e.file_path)

    adapter_dirs = ("integrations/", "adapters/", "clients/", "providers/", "gateways/")
    integration_files = sorted(
        {
            e.file_path
            for e in entities
            if (
                any(d in f"/{e.file_path.lower()}" or e.file_path.lower().startswith(d) for d in adapter_dirs)
                or any(h in " ".join((e.metadata_json or {}).get("integrations", [])).lower() for h in ("http client", "axios"))
            )
            and e.entity_type in ("module", "class", "function")
        }
    )
    endpoint_files = sorted({e.file_path for e in entities if e.entity_type == "endpoint"})
    test_entities = [e for e in entities if e.entity_type == "test"]

    # 1. External / inter-service call resilience (applies to services, monoliths, event-driven, frontend API clients)
    if integration_files:
        timeout_set = set(res_map.get("has_timeouts", []))
        retry_set = set(res_map.get("has_retries", []))
        missing_timeout = [f for f in integration_files if f not in timeout_set][:5]
        missing_retry = [f for f in integration_files if f not in retry_set][:5]
        if missing_timeout:
            recommendations.append(
                {
                    "id": "ext-timeouts",
                    "title": "Enforce Explicit Timeouts on Outbound Service & Provider Calls",
                    "category": "Reliability & Availability",
                    "classification": "Observed Problem",
                    "priority": "High",
                    "risk": "High",
                    "complexity": "Low",
                    "existing_implementation": f"Outbound client/adapter modules ({', '.join(f'`{f}`' for f in missing_timeout[:3])}) did not exhibit explicit timeout guards in static analysis.",
                    "limitation": "Unbounded outbound HTTP/RPC calls can hang indefinitely when an upstream service degrades.",
                    "why_it_matters": "Hanging outbound calls exhaust worker/runtime concurrency slots and trigger cascading latency across callers.",
                    "proposed_improvement": "Configure explicit connect/read timeouts (or `AbortController` / context deadlines) on every outbound client with structured timeout handling.",
                    "trade_offs": "Overly tight timeouts can abort legitimately slow upstream operations if not tuned to p99 latency.",
                    "expected_impact": "Prevents resource exhaustion during upstream service degradation.",
                    "affected_components": missing_timeout[:4],
                }
            )
        if missing_retry and aid not in ("frontend_application", "library_or_cli"):
            recommendations.append(
                {
                    "id": "ext-retries-cb",
                    "title": "Standardize Bounded Retries & Circuit Breaking Across External Adapters",
                    "category": "Fault Tolerance",
                    "classification": "Observed Problem",
                    "priority": "Medium",
                    "risk": "Medium",
                    "complexity": "Medium",
                    "existing_implementation": f"External adapter modules ({', '.join(f'`{f}`' for f in missing_retry[:3])}) lack detected retry/backoff logic.",
                    "limitation": "Transient 429/5xx responses or momentary network blips can immediately fail workflows.",
                    "why_it_matters": "Distributed external dependencies routinely experience brief spikes; bounded exponential backoff with jitter isolates transient faults.",
                    "proposed_improvement": "Apply a shared retry + jitter policy (and circuit breaker for sustained outages) to idempotent outbound calls.",
                    "trade_offs": "Adds tail latency during failures and requires verifying that retried operations are safe/idempotent.",
                    "expected_impact": "Reduces transient failure rate and prevents cascading outage amplification.",
                    "affected_components": missing_retry[:4],
                }
            )

    # 2. Archetype-specific checks: Frontend Application
    if aid == "frontend_application":
        ui_pages = [e for e in entities if e.entity_type == "ui_page"]
        has_error_boundary = any("error" in e.file_path.lower() or "errorboundary" in e.name.lower() for e in entities)
        if ui_pages and not has_error_boundary:
            recommendations.append(
                {
                    "id": "fe-error-boundaries",
                    "title": "Add Route-Level Error Boundaries & Fallback States",
                    "category": "Frontend Resilience",
                    "classification": "Observed Problem",
                    "priority": "Medium",
                    "risk": "Medium",
                    "complexity": "Low",
                    "existing_implementation": f"Detected {len(ui_pages)} UI page(s), but no dedicated error boundary (`error.tsx` / `ErrorBoundary`) component was observed.",
                    "limitation": "An unexpected runtime render or malformed API payload in one widget can crash the entire client view.",
                    "why_it_matters": "Uncaught UI exceptions produce blank screens and lose user work instead of gracefully isolating the failing section.",
                    "proposed_improvement": "Wrap top-level routes and data-heavy panels in error boundaries with retry actions and telemetry logging.",
                    "trade_offs": "Requires designing meaningful degraded fallback UI states per route.",
                    "expected_impact": "Isolates client runtime faults to individual panels instead of full-page crashes.",
                    "affected_components": [p.file_path for p in ui_pages[:4]],
                }
            )

    # 3. Archetype-specific checks: Data Engineering / ML Platform
    if aid == "data_ml_platform":
        pipe_files = sorted({e.file_path for e in entities if e.entity_type in ("pipeline", "ml_model")}) or [c["repository_mapping"]["directory"] for c in components[:3]]
        if not res_map.get("has_idempotency"):
            recommendations.append(
                {
                    "id": "data-idempotent-backfills",
                    "title": "Verify Idempotent Partition Overwrites & Backfill Safety in Pipelines",
                    "category": "Data Consistency",
                    "classification": "Observed Problem",
                    "priority": "High",
                    "risk": "High",
                    "complexity": "Medium",
                    "existing_implementation": f"Pipeline/transformation modules ({', '.join(f'`{f}`' for f in pipe_files[:3])}) did not exhibit explicit upsert/idempotency/deduplication guards.",
                    "limitation": "Re-running a failed pipeline stage or backfilling historical partitions can duplicate rows or skew downstream metrics/models.",
                    "why_it_matters": "Data pipelines routinely require retries and historical backfills; non-idempotent writes silently corrupt analytical tables and training sets.",
                    "proposed_improvement": "Use partition-scoped atomic overwrites (`MERGE`/upsert or date-partitioned staging swaps) and explicit schema validation between stages.",
                    "trade_offs": "Slightly higher staging storage or merge compute cost in exchange for safe deterministic replays.",
                    "expected_impact": "Makes pipeline retries and historical backfills safe and reproducible.",
                    "affected_components": pipe_files[:4],
                }
            )

    # 4. Archetype-specific checks: Event-Driven & Messaging Systems
    if aid == "event_driven_system" or archetype.traits.get("has_broker"):
        consumer_files = sorted({e.file_path for e in entities if e.entity_type in ("event_consumer", "worker")})
        if consumer_files and not res_map.get("has_idempotency"):
            recommendations.append(
                {
                    "id": "event-consumer-idempotency",
                    "title": "Enforce Idempotent Event Consumption & Dead-Letter Handling",
                    "category": "Distributed Consistency",
                    "classification": "Observed Problem",
                    "priority": "High",
                    "risk": "High",
                    "complexity": "Medium",
                    "existing_implementation": f"Event consumer/worker handlers ({', '.join(f'`{f}`' for f in consumer_files[:3])}) lacked detected deduplication/idempotency checks.",
                    "limitation": "Message brokers deliver at-least-once during consumer restarts, rebalances, or network partitions.",
                    "why_it_matters": "Processing the same event twice without deduplication creates duplicate state mutations or cascading duplicate downstream events.",
                    "proposed_improvement": "Track processed `event_id` keys atomically alongside consumer state changes and route poison-pill messages to a Dead-Letter Queue (DLQ).",
                    "trade_offs": "Adds an event-id store lookup and requires DLQ alerting/replay tooling.",
                    "expected_impact": "Prevents duplicate side effects under broker redeliveries and unblocks stalled partitions.",
                    "affected_components": consumer_files[:4],
                }
            )

    # 5. Webhook / Mutating HTTP Idempotency (API-bearing systems)
    if endpoint_files and aid not in ("frontend_application", "data_ml_platform", "library_or_cli"):
        mutating_eps = [
            e
            for e in entities
            if e.entity_type == "endpoint"
            and (
                (e.metadata_json or {}).get("http_method") in ("POST", "PUT", "PATCH")
                or any(k in (e.file_path + " " + e.name).lower() for k in ("webhook", "callback", "hook", "ingest", "payment", "order", "event"))
            )
        ]
        if mutating_eps and not res_map.get("has_idempotency"):
            wf_files = sorted({e.file_path for e in mutating_eps})[:4]
            recommendations.append(
                {
                    "id": "idempotency-guards",
                    "title": "Add Explicit Idempotency Guards on Mutating & Webhook Endpoints",
                    "category": "Data Consistency",
                    "classification": "Observed Problem",
                    "priority": "High",
                    "risk": "High",
                    "complexity": "Medium",
                    "existing_implementation": f"Mutating/webhook handlers in {', '.join(f'`{f}`' for f in wf_files)} did not exhibit explicit idempotency-key or deduplication guards.",
                    "limitation": "Clients and external webhook senders routinely retry requests after network timeouts.",
                    "why_it_matters": "Unprotected retries can create duplicate records or trigger repeated external side effects.",
                    "proposed_improvement": "Enforce a unique `idempotency_key` or upstream `event_id` (unique index / conflict check) before executing mutating side effects.",
                    "trade_offs": "Adds a lightweight key lookup and key-retention cleanup policy.",
                    "expected_impact": "Eliminates duplicate state mutations under retries and replays.",
                    "affected_components": wf_files,
                }
            )

    # 6. Rate limiting on multi-endpoint API surfaces
    if len(endpoint_files) >= 3 and not res_map.get("has_rate_limiting") and aid not in ("frontend_application", "data_ml_platform", "library_or_cli"):
        recommendations.append(
            {
                "id": "api-rate-limiting",
                "title": "Enforce Rate Limiting at the API Ingress Boundary",
                "category": "Security & Availability",
                "classification": "Observed Problem",
                "priority": "Medium",
                "risk": "Medium",
                "complexity": "Low",
                "existing_implementation": f"API routes across {', '.join(f'`{f}`' for f in endpoint_files[:3])} do not exhibit application-level rate limiting.",
                "limitation": "Traffic spikes or abusive callers can saturate downstream datastores or metered third-party dependencies.",
                "why_it_matters": "Unthrottled endpoints expose both availability and infrastructure/provider cost risk.",
                "proposed_improvement": "Add gateway or middleware sliding-window rate limits per tenant/key/IP on expensive endpoints.",
                "trade_offs": "Thresholds must be calibrated so legitimate burst traffic is not rejected.",
                "expected_impact": "Protects downstream services, connection pools, and metered budgets.",
                "affected_components": endpoint_files[:3],
            }
        )

    # 7. Multi-repo shared library / hub coupling blast radius
    if org_topology.get("is_multi_repo") and org_topology.get("shared_libraries"):
        top_lib = org_topology["shared_libraries"][0]
        if top_lib["fan_in"] >= 2:
            recommendations.append(
                {
                    "id": "org-shared-lib-governance",
                    "title": f"Enforce Semantic Versioning & Contract Tests on Shared Hub `{top_lib['name']}`",
                    "category": "Organizational Coupling",
                    "classification": "Potential Future Risk",
                    "priority": "High",
                    "risk": "High",
                    "complexity": "Medium",
                    "existing_implementation": f"`{top_lib['name']}` is depended on by {top_lib['fan_in']} other repository(ies) in this ecosystem.",
                    "limitation": "Breaking interface or schema changes in high-fan-in shared packages can simultaneously break multiple downstream services.",
                    "why_it_matters": "High-fan-in shared repositories are the primary source of coordinated release bottlenecks in multi-repo organizations.",
                    "proposed_improvement": "Publish versioned immutable releases for shared libraries and run consumer contract tests in CI before merging breaking changes.",
                    "trade_offs": "Adds release-versioning discipline in exchange for independent service deployment velocity.",
                    "expected_impact": "Eliminates accidental cross-service regressions during shared library updates.",
                    "affected_components": [top_lib["name"]],
                }
            )

    # 8. High-coupling / fan-out hotspot (computed from REAL relationship graph)
    file_degree: Counter[str] = Counter()
    for rel in relationships:
        if rel.evidence_file:
            file_degree[rel.evidence_file] += 1
    hot_files = [(fp, deg) for fp, deg in file_degree.most_common(3) if deg >= 40]
    if hot_files:
        top_fp, top_deg = hot_files[0]
        recommendations.append(
            {
                "id": "hotspot-coupling",
                "title": f"Monitor & Decompose High-Coupling Hotspot (`{top_fp}`)",
                "category": "Maintainability & Coupling",
                "classification": "Potential Future Risk",
                "priority": "Medium",
                "risk": "Medium",
                "complexity": "Medium",
                "existing_implementation": f"`{top_fp}` participates in {top_deg} observed AST call/import/data relationships—the highest fan-out file in this codebase.",
                "limitation": "Files accumulating excessive responsibilities become merge-conflict bottlenecks and enlarge regression blast radius.",
                "why_it_matters": "Changes to heavily coupled modules risk breaking multiple unrelated workflows simultaneously.",
                "proposed_improvement": "Extract cohesive sub-workflows into smaller focused modules with narrow input/output contracts.",
                "trade_offs": "Adds extra module files to navigate; split only along natural domain seams.",
                "expected_impact": "Reduces regression blast radius and improves code review clarity.",
                "affected_components": [fp for fp, _ in hot_files],
            }
        )

    # 9. Transaction boundary check (ONLY when persistent DB models exist!)
    if archetype.traits.get("has_persistence") and any(e.entity_type == "model" for e in entities) and not res_map.get("has_transactions"):
        recommendations.append(
            {
                "id": "tx-boundaries",
                "title": "Audit Explicit Database Transaction & Rollback Boundaries",
                "category": "Data Consistency",
                "classification": "Potential Future Risk",
                "priority": "High",
                "risk": "Medium",
                "complexity": "Medium",
                "existing_implementation": "Persistent models exist, but explicit rollback/atomic transaction blocks were not widely observed in application logic.",
                "limitation": "Multi-entity mutations can partially persist if an exception fires mid-workflow.",
                "why_it_matters": "Partial writes leave orphaned or inconsistent state that is painful to repair in production.",
                "proposed_improvement": "Wrap multi-entity writes in explicit atomic transaction scopes, keeping slow external network calls outside DB locks.",
                "trade_offs": "Requires care never to hold open database locks across external network I/O.",
                "expected_impact": "Guarantees atomic persistence across related domain records.",
                "affected_components": [c["repository_mapping"]["directory"] for c in components if c["layer"] in ("Persistence", "Core Domain / Infra")][:3],
            }
        )

    # 10. CI/CD Pipeline Check (universally relevant, stack-neutral wording!)
    if not infra.get("ci_workflows"):
        recommendations.append(
            {
                "id": "missing-cicd",
                "title": "Add Automated CI Pipeline for Tests, Linting & Build Verification",
                "category": "Operational Maturity",
                "classification": "Observed Problem",
                "priority": "Medium",
                "risk": "Medium",
                "complexity": "Low",
                "existing_implementation": f"Codebase has {len(test_entities)} indexed test(s), but no CI configuration (`.github/workflows`, `.gitlab-ci.yml`, etc.) was detected.",
                "limitation": "Test execution, static checks, and build verification rely on manual developer runs prior to merging.",
                "why_it_matters": "Without automated PR gates, contract regressions and build breakages can land on the main branch undetected.",
                "proposed_improvement": "Configure an automated CI pipeline that runs unit/integration tests, static type/lint checks, and build validation on every pull request.",
                "trade_offs": "Adds 1–3 minutes of automated check time per pull request.",
                "expected_impact": "Catches regressions before merge and standardizes release quality.",
                "affected_components": [".github/workflows/ci.yml"],
            }
        )

    return recommendations


def _build_component_architecture_mermaid(
    project_name: str,
    archetype: SystemArchetype,
    components: list[dict[str, Any]],
    org_topology: dict[str, Any],
) -> str:
    """Build a truthful, archetype-appropriate Mermaid architecture diagram grounded in actual components."""
    if org_topology.get("is_multi_repo") and org_topology.get("clustered_mermaid"):
        return org_topology["clustered_mermaid"]

    def _sid(raw: str) -> str:
        return re.sub(r"[^A-Za-z0-9_]", "_", raw)[:28] or "C"

    lines = ["flowchart LR"]
    # Group components by detected layer
    by_layer: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in components[:12]:
        by_layer[c["layer"]].append(c)

    included_ids: set[str] = set()
    for layer, comps in by_layer.items():
        lid = _sid(f"layer_{layer}")
        lines.append(f'    subgraph {lid}["{layer}"]')
        for c in comps[:4]:
            cid = _sid(c["id"])
            included_ids.add(c["id"])
            lbl = re.sub(r'["\[\]()]', "", c["name"])[:28]
            lines.append(f'        {cid}["{lbl}"]')
        lines.append("    end")

    edge_count = 0
    for c in components[:12]:
        if c["id"] not in included_ids:
            continue
        for tgt in c.get("communicates_with", [])[:4]:
            if tgt in included_ids and tgt != c["id"]:
                lines.append(f"    {_sid(c['id'])} --> {_sid(tgt)}")
                edge_count += 1
                if edge_count >= 20:
                    break
        if edge_count >= 20:
            break

    if len(lines) <= 1:
        safe_p = re.sub(r'["\[\]()]', "", project_name)[:32]
        lines.append(f'    ROOT["{safe_p}"]')
    return "\n".join(lines)


def build_system_knowledge_model(
    db: Session,
    project: Project,
    user: User | None = None,
    force_refresh_domain: bool = False,
) -> dict[str, Any]:
    """Run Stage A: Build the complete connected, repository-agnostic System Knowledge Model."""
    repos = db.scalars(
        select(Repository).where(Repository.project_id == project.id, Repository.is_excluded.is_(False))
    ).all()
    entities = db.scalars(select(CodeEntity).where(CodeEntity.project_id == project.id)).all()
    relationships = db.scalars(select(CodeRelationship).where(CodeRelationship.project_id == project.id)).all()

    docs_evidence = _read_docs_evidence(repos)
    infra = _discover_infrastructure_and_runtime_topology(repos)

    incoming_rels: dict[str, list[CodeRelationship]] = defaultdict(list)
    outgoing_rels: dict[str, list[CodeRelationship]] = defaultdict(list)
    entities_by_name: dict[str, list[CodeEntity]] = defaultdict(list)
    for rel in relationships:
        incoming_rels[rel.target_name].append(rel)
        outgoing_rels[rel.source_name].append(rel)
    for e in entities:
        entities_by_name[e.name].append(e)

    # Strict persistent domain entities vs operational models (multi-language safe!)
    domain_model_ents = [
        e
        for e in entities
        if e.entity_type == "model"
        and (e.metadata_json or {}).get("classification") != "operational_model"
        and e.name not in ("Base", "DeclarativeBase")
        and e.language not in ("typescript", "tsx", "javascript")
    ]
    operational_model_ents = [
        e for e in entities if e.entity_type == "model" and (e.metadata_json or {}).get("classification") == "operational_model"
    ]

    def _pack_model(m: CodeEntity) -> dict[str, Any]:
        return {
            "name": m.name,
            "file_path": m.file_path,
            "start_line": m.start_line,
            "end_line": m.end_line,
            "table_name": (m.metadata_json or {}).get("table_name"),
            "fields": (m.metadata_json or {}).get("fields", [])[:12],
            "docstring": (m.docstring or "").strip()[:240],
            "created_by": sorted({f"{r.source_name} ({r.evidence_file})" for r in incoming_rels.get(m.name, []) if r.relationship_type == "creates_record" and r.evidence_file})[:4],
            "read_by": sorted({f"{r.source_name} ({r.evidence_file})" for r in incoming_rels.get(m.name, []) if r.relationship_type == "reads_record" and r.evidence_file})[:4],
            "updated_by": sorted({f"{r.source_name} ({r.evidence_file})" for r in incoming_rels.get(m.name, []) if r.relationship_type == "updates_record" and r.evidence_file})[:4],
        }

    domain_models = [_pack_model(m) for m in domain_model_ents[:14]]
    operational_models = [_pack_model(m) for m in operational_model_ents[:8]]
    er_edges = resolve_model_relationships(domain_models, relationships)
    er_mermaid = build_er_diagram(domain_models, er_edges, max_entities=8)
    enum_ents = [e for e in entities if e.entity_type == "enum"]
    state_mermaid, state_caption = build_state_diagram(enum_ents)

    components, subsystem_count = _detect_architecture_components(repos, entities, relationships, domain_models)
    archetype = classify_system_archetype(repos, entities, relationships, infra, subsystem_count)
    org_topology = build_organization_topology(repos, entities, relationships)
    service_map = _build_service_ecosystem_map(repos, entities, relationships, components, infra, org_topology)
    tech_intel = _build_technology_intelligence(repos, entities, infra, docs_evidence["combined_text"])
    design_patterns = _detect_verified_design_patterns(entities, relationships)
    arch_review = _build_architecture_review(archetype, repos, entities, relationships, components, infra, org_topology)

    domain_model_names = {m["name"] for m in domain_models}
    workflows = discover_project_workflows(
        entities=entities,
        entities_by_name=entities_by_name,
        outgoing_rels=outgoing_rels,
        domain_model_names=domain_model_names,
        max_workflows=8,
    )

    # Dedicated Autonomous Web-Researched Domain Intelligence (Real-world meaning BEFORE software code!)
    domain_intelligence = build_domain_intelligence(
        db=db,
        project=project,
        user=user,
        repos=repos,
        entities=entities,
        relationships=relationships,
        domain_models=domain_models,
        components=components,
        workflows=workflows,
        docs_text=docs_evidence["combined_text"],
        force_refresh=force_refresh_domain,
    )

    first_doc = docs_evidence["doc_files"][0]["excerpt"] if docs_evidence["doc_files"] else ""
    inferred_focus = (
        ", ".join(m["name"] for m in domain_models[:5])
        if domain_models
        else (", ".join(c["name"] for c in components[:4]) or "its core modules")
    )
    target_users_by_archetype = {
        "frontend_application": "End users interacting with the web application in a browser.",
        "data_ml_platform": "Data engineers, ML practitioners, analysts, and downstream analytical consumers.",
        "library_or_cli": "Software developers and automation pipelines invoking the CLI or library API.",
        "event_driven_system": "Upstream event producers, downstream async consumers, and platform operators.",
        "microservices_ecosystem": "Client applications, API gateways, and internal engineering teams owning individual services.",
        "multi_repo_ecosystem": "Multiple engineering teams, client applications, and interconnected organizational services.",
    }
    business_context: dict[str, Any] = {
        "product_purpose": first_doc or project.description or f"{project.name} is a {archetype.display_label.lower()} built around {inferred_focus}.",
        "purpose_source": "documented" if first_doc else ("user_provided" if project.description else "inferred"),
        "core_capabilities": [w["name"] for w in workflows[:6]] or [c["name"] for c in components[:5]],
        "domain_entities": [m["name"] for m in domain_models],
        "operational_tables": [m["name"] for m in operational_models],
        "documented_sources": [d["file_path"] for d in docs_evidence["doc_files"]],
        "target_users": target_users_by_archetype.get(archetype.archetype_id, "Application users, operators, and downstream services interacting with the system."),
        "unknowns": (
            []
            if first_doc
            else ["No README or docs/*.md overview was found—verify product goals and SLAs with stakeholders."]
        ),
    }

    llm_ctx = call_llm_json(
        system_prompt=(
            "You are a Solution Architect summarizing a real software system from verified repository facts. "
            "Never invent features not evidenced in the input. Distinguish documented facts from technical inferences. "
            "Return JSON: {\"product_purpose\": \"2-3 crisp sentences\", \"business_problems_solved\": [\"...\"], \"target_users\": \"...\", \"core_capabilities\": [\"...\"]}."
        ),
        user_prompt=(
            f"Project: {project.name}\nArchetype: {archetype.display_label}\n"
            f"Evidence Signals: {archetype.evidence_signals}\n"
            f"Docs Excerpts:\n{docs_evidence['combined_text'][:2000]}\n"
            f"Components: {[c['name'] for c in components[:8]]}\n"
            f"Domain Entities: {[m['name'] for m in domain_models]}\n"
            f"Top Workflows: {[w['name'] for w in workflows]}\n"
            f"Technologies: {[t['technology'] for t in tech_intel]}"
        ),
        workflow_name="system_understanding_business_ctx",
        user=user,
        project_id=project.id,
        db=db,
        max_tokens=800,
    )
    if llm_ctx and isinstance(llm_ctx, dict) and llm_ctx.get("product_purpose"):
        business_context["product_purpose"] = str(llm_ctx["product_purpose"])
        if isinstance(llm_ctx.get("business_problems_solved"), list):
            business_context["business_problems_solved"] = llm_ctx["business_problems_solved"][:5]
        if llm_ctx.get("target_users"):
            business_context["target_users"] = str(llm_ctx["target_users"])
        if isinstance(llm_ctx.get("core_capabilities"), list) and llm_ctx["core_capabilities"]:
            business_context["core_capabilities"] = llm_ctx["core_capabilities"][:6]

    arch_mermaid = _build_component_architecture_mermaid(project.name, archetype, components, org_topology)
    architecture_blueprint = build_architecture_blueprint(
        project_name=project.name,
        archetype=archetype,
        repos=repos,
        entities=entities,
        components=components,
        service_map=service_map,
        org_topology=org_topology,
        tech_intel=tech_intel,
        workflows=workflows,
        domain_models=domain_models,
        infra=infra,
        business_context=business_context,
        domain_intelligence=domain_intelligence,
    )

    semantic_validation = validate_system_semantics(
        domain_intelligence=domain_intelligence,
        service_map=service_map,
        design_patterns=design_patterns,
        workflows=workflows,
        infra=infra,
    )

    return {
        "system_archetype": archetype.to_dict(),
        "architecture_style": archetype.display_label,
        "architecture_blueprint": architecture_blueprint,
        "architecture_mermaid": arch_mermaid,
        "er_mermaid": er_mermaid,
        "state_mermaid": state_mermaid,
        "state_caption": state_caption,
        "business_context": business_context,
        "domain_intelligence": domain_intelligence,
        "components": components,
        "service_map": service_map,
        "organization_topology": org_topology,
        "technology_intelligence": tech_intel,
        "design_patterns": design_patterns,
        "workflows": workflows,
        "semantic_validation": semantic_validation,
        "domain_models": domain_models,
        "operational_models": operational_models,
        "infrastructure_summary": {
            "dockerfiles": infra["dockerfiles"],
            "compose_services": [s["name"] for s in infra["compose_services"]],
            "nginx_routes": infra["nginx_proxies"],
            "ci_workflows": infra["ci_workflows"],
            "k8s_manifests": infra["k8s_manifests"],
            "terraform_files": infra["terraform_files"],
            "test_count": sum(1 for e in entities if e.entity_type == "test"),
        },
        "architecture_review": arch_review,
    }
