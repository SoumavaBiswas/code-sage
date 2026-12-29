"""Evidence-Driven, Architecture-Agnostic System Archetype Classifier.

Classifies any connected repository or multi-repository ecosystem from observed structural,
runtime, language, and framework evidence—never forcing a predefined architecture style.

Archetype IDs:
- `multi_repo_ecosystem`: Multi-repository / organizational ecosystem (2+ repositories)
- `microservices_ecosystem`: Multi-service containerized/distributed architecture (multiple independent app services)
- `event_driven_system`: Event-driven / streaming distributed system (message brokers, producers/consumers, async topologies)
- `data_ml_platform`: Data engineering, analytics, ETL/ELT, or ML training/inference platform
- `frontend_application`: Frontend-heavy web/SPA/SSR application (React/Next/Vue/Angular/Svelte without backend DB/API core)
- `modular_monolith`: Modular monolith (or full-stack modular monolith) with clear layered/domain subsystems
- `simple_monolith`: Compact single-service monolithic application
- `library_or_cli`: Developer tool, SDK, reusable library, or CLI application
- `hybrid_system`: Hybrid / specialized system combining multiple distinct paradigms
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.models import CodeEntity, CodeRelationship, Repository


@dataclass
class SystemArchetype:
    archetype_id: str
    display_label: str
    summary: str
    primary_paradigm: str
    evidence_signals: list[str] = field(default_factory=list)
    traits: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "archetype_id": self.archetype_id,
            "display_label": self.display_label,
            "summary": self.summary,
            "primary_paradigm": self.primary_paradigm,
            "evidence_signals": self.evidence_signals,
            "traits": self.traits,
        }


FRONTEND_FRAMEWORKS = {
    "React", "Next.js", "Vue.js", "Nuxt", "Svelte", "SvelteKit", "Angular", "Vite", "Astro", "Remix", "Tailwind CSS",
}
DATA_ML_FRAMEWORKS = {
    "Apache Airflow", "Dagster", "Prefect", "Apache Spark", "dbt", "Polars", "Pandas", "DuckDB",
    "PyTorch", "TensorFlow", "scikit-learn", "XGBoost", "LightGBM", "MLflow", "Ray",
    "Hugging Face Transformers", "Feast Feature Store", "Great Expectations", "Apache Flink",
}
MESSAGING_FRAMEWORKS = {
    "Apache Kafka", "RabbitMQ", "NATS", "MassTransit", "BullMQ", "Celery", "Temporal",
}
CLI_FRAMEWORKS = {"Typer CLI", "Click CLI", "Cobra CLI", "Clap CLI"}
BACKEND_FRAMEWORKS = {
    "FastAPI", "Django", "Flask", "Litestar", "Express.js", "Fastify", "NestJS", "Hono", "Koa",
    "Go Gin", "Go Fiber", "Go Echo", "Go Chi", "Spring Boot", "Quarkus", "Axum", "Actix Web",
    "ASP.NET Core", "Laravel", "Symfony", "gRPC", "GraphQL", "Apollo GraphQL", "tRPC",
}


def classify_system_archetype(
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    infra: dict[str, Any],
    subsystem_count: int,
) -> SystemArchetype:
    """Classify the connected codebase strictly from observed evidence."""
    all_frameworks: set[str] = set()
    for r in repos:
        all_frameworks.update(r.frameworks or [])
    all_frameworks.update(infra.get("detected_infra_tech", {}).keys())

    # Count non-config, non-test code entities
    code_ents = [
        e for e in entities
        if e.entity_type not in ("config", "test")
        and "/tests/" not in f"/{e.file_path.lower()}"
        and not e.file_path.lower().startswith("tests/")
    ]
    endpoints = [e for e in code_ents if e.entity_type == "endpoint"]
    models = [
        e for e in code_ents
        if e.entity_type == "model"
        and e.language not in ("typescript", "tsx", "javascript")
        and (e.metadata_json or {}).get("classification") != "operational_model"
    ]
    workers_and_events = [e for e in code_ents if e.entity_type in ("worker", "event_producer", "event_consumer")]
    pipeline_ents = [e for e in code_ents if e.entity_type in ("pipeline", "ml_model")]
    ui_ents = [e for e in code_ents if e.entity_type in ("ui_page", "ui_component", "ui_hook")]
    cli_ents = [e for e in code_ents if e.entity_type == "cli_command"]

    # Language ratios
    lang_counts: dict[str, int] = {}
    for e in code_ents:
        if e.entity_type in ("module", "entrypoint"):
            lang_counts[e.language] = lang_counts.get(e.language, 0) + 1
    total_mod_files = max(1, sum(lang_counts.values()))
    fe_lang_files = lang_counts.get("tsx", 0) + sum(
        1
        for e in code_ents
        if e.entity_type in ("module", "entrypoint")
        and e.language in ("typescript", "javascript")
        and any(seg in f"/{e.file_path.lower()}" for seg in ("/components/", "/pages/", "/hooks/", "/store/", "/app/", "/src/ui/", "/views/"))
    )

    # Strict deployment-boundary classification of Compose / K8s containers:
    # NEVER count databases, vector DBs, brokers, proxies, LLM proxies, observability, one-shot init/eval jobs,
    # frontend apps, or background workers as "multiple backend microservices"!
    infra_keywords = (
        "postgres", "mysql", "mariadb", "mongo", "redis", "valkey", "memcached",
        "kafka", "zookeeper", "redpanda", "rabbit", "nats", "pulsar",
        "nginx", "caddy", "traefik", "envoy", "haproxy",
        "minio", "s3", "localstack", "neo4j", "chromadb", "chroma", "qdrant", "weaviate", "milvus", "pinecone",
        "elasticsearch", "opensearch", "clickhouse", "duckdb",
        "prometheus", "grafana", "jaeger", "tempo", "loki", "otel", "langfuse",
        "litellm", "ollama", "vllm", "mailhog", "pgadmin", "adminer", "flower", "keycloak", "vault", "consul", "etcd",
    )
    oneshot_or_aux_keywords = ("-init", "_init", "init", "migrate", "migration", "seed", "setup", "eval", "benchmark")
    worker_keywords = ("worker", "beat", "scheduler", "consumer")
    frontend_container_keywords = ("frontend", "web", "ui", "portal", "client", "storefront")

    compose_services = infra.get("compose_services", [])
    compose_backend_services = [
        s for s in compose_services
        if not any(k in f"{s['name']} {s.get('image', '')}".lower() for k in infra_keywords)
        and not any(k in s["name"].lower() for k in oneshot_or_aux_keywords)
        and not any(k in s["name"].lower() for k in worker_keywords)
        and not any(k in s["name"].lower() for k in frontend_container_keywords)
    ]
    compose_worker_services = [
        s for s in compose_services
        if any(k in s["name"].lower() for k in worker_keywords)
        and not any(k in f"{s['name']} {s.get('image', '')}".lower() for k in infra_keywords)
    ]
    k8s_deployments = [
        d for d in infra.get("k8s_deployments", [])
        if d.get("kind") in ("Deployment", "StatefulSet")
        and not any(k in d.get("name", "").lower() for k in infra_keywords + oneshot_or_aux_keywords + worker_keywords + frontend_container_keywords)
    ]

    # Detect independent service directories (e.g., services/auth, services/orders, services/billing)
    # Require >= 3 separate top-level service folders under services/ | microservices/ | apps/
    service_dirs = {
        e.file_path.split("/")[1]
        for e in code_ents
        if e.file_path.startswith(("services/", "microservices/", "apps/"))
        and len(e.file_path.split("/")) >= 3
    }

    has_frontend = bool(all_frameworks & FRONTEND_FRAMEWORKS) or bool(ui_ents) or (fe_lang_files / total_mod_files >= 0.4)
    has_backend_api = bool(endpoints) or bool(all_frameworks & BACKEND_FRAMEWORKS)
    has_persistence = bool(models) or any(t in all_frameworks for t in ("PostgreSQL", "SQLAlchemy ORM", "Prisma", "MongoDB", "GORM", "Hibernate", "Diesel ORM"))
    has_data_ml = bool(all_frameworks & DATA_ML_FRAMEWORKS) or bool(pipeline_ents) or any(
        k in e.file_path.lower() for e in code_ents[:150] for k in ("/dags/", "/pipelines/", "/etl/", "/dbt/", "/training/", "/features/", "/notebooks/")
    )
    has_messaging = bool(all_frameworks & MESSAGING_FRAMEWORKS) or len(workers_and_events) >= 2 or bool(compose_worker_services)
    has_broker = bool(all_frameworks & {"Apache Kafka", "RabbitMQ", "NATS", "MassTransit"}) or any(
        any(b in f"{s['name']} {s.get('image', '')}".lower() for b in ("kafka", "rabbit", "nats"))
        for s in compose_services
    )
    has_cli = bool(all_frameworks & CLI_FRAMEWORKS) or len(cli_ents) >= 1
    # Microservices requires genuine multi-backend deployment boundaries (2+ distinct backend containers/K8s deployments OR 3+ service_dirs)!
    has_multi_service_topology = len(compose_backend_services) >= 2 or len(service_dirs) >= 3 or len(k8s_deployments) >= 2

    traits = {
        "has_frontend": has_frontend,
        "has_backend_api": has_backend_api,
        "has_persistence": has_persistence,
        "has_data_ml": has_data_ml,
        "has_messaging": has_messaging,
        "has_broker": has_broker,
        "has_cli": has_cli,
        "has_multi_repo": len(repos) > 1,
        "has_multi_service_topology": has_multi_service_topology,
    }

    signals: list[str] = []
    if len(repos) > 1:
        signals.append(f"{len(repos)} interconnected repositories discovered")
    if compose_backend_services:
        signals.append(f"{len(compose_backend_services)} independently deployed backend service(s) in Compose ({', '.join(s['name'] for s in compose_backend_services[:4])})")
    if compose_worker_services:
        signals.append(f"{len(compose_worker_services)} background worker container(s) ({', '.join(s['name'] for s in compose_worker_services[:3])})")
    if service_dirs:
        signals.append(f"{len(service_dirs)} service directories ({', '.join(sorted(service_dirs)[:4])})")
    if endpoints:
        signals.append(f"{len(endpoints)} API/RPC endpoint(s)")
    if models:
        signals.append(f"{len(models)} persistent data model(s)")
    if workers_and_events:
        signals.append(f"{len(workers_and_events)} async worker / event producer-consumer component(s)")
    if pipeline_ents or (all_frameworks & DATA_ML_FRAMEWORKS):
        signals.append(f"Data/ML stack: {', '.join(sorted(all_frameworks & DATA_ML_FRAMEWORKS)[:4]) or 'pipeline modules'}")
    if ui_ents or (all_frameworks & FRONTEND_FRAMEWORKS):
        signals.append(f"Frontend stack: {', '.join(sorted(all_frameworks & FRONTEND_FRAMEWORKS)[:4]) or 'UI components'}")
    if cli_ents or (all_frameworks & CLI_FRAMEWORKS):
        signals.append(f"CLI / Developer Tool surface ({len(cli_ents)} command(s))")

    # 1. Multi-Repository Organizational Ecosystem
    if len(repos) > 1:
        style_suffix = " (Event-Driven)" if has_broker else (" (Microservices & Shared Libraries)" if has_backend_api else "")
        return SystemArchetype(
            archetype_id="multi_repo_ecosystem",
            display_label=f"Multi-Repository Organizational Ecosystem{style_suffix}",
            summary=f"A {len(repos)}-repository software ecosystem with distinct service/library ownership and cross-repository contracts.",
            primary_paradigm="distributed_organization",
            evidence_signals=signals,
            traits=traits,
        )

    # 2. Data Engineering / ML Platform (when data/ML dominates over web CRUD)
    if has_data_ml and (len(pipeline_ents) >= 1 or (not has_frontend and len(endpoints) <= 2)):
        return SystemArchetype(
            archetype_id="data_ml_platform",
            display_label="Data Engineering & ML Platform",
            summary="An analytical, ETL/ELT, or machine learning pipeline system focused on data ingestion, transformations, feature/model lifecycles, and orchestration.",
            primary_paradigm="data_pipeline",
            evidence_signals=signals,
            traits=traits,
        )

    # 3. Frontend-Heavy Web Application (UI-dominant, no backend DB/API core)
    if has_frontend and not has_persistence and len(endpoints) <= 2 and not has_multi_service_topology and not has_broker:
        return SystemArchetype(
            archetype_id="frontend_application",
            display_label="Frontend Web Application (SPA / SSR)",
            summary="A client-centric web application organized around routes/pages, reusable UI components, client/server state management, and external API integrations.",
            primary_paradigm="frontend_ui",
            evidence_signals=signals,
            traits=traits,
        )

    # 4. Event-Driven System (explicit message broker + event producers/consumers)
    if has_broker and (len(workers_and_events) >= 2 or has_multi_service_topology or bool(compose_worker_services)):
        ed_label = (
            "Event-Driven Distributed System"
            if has_multi_service_topology
            else "Modular Monolith with Event-Driven Workers"
        )
        return SystemArchetype(
            archetype_id="event_driven_system",
            display_label=ed_label,
            summary="An asynchronous, message-brokered system where producers and background workers coordinate domain workflows through events, streams, or durable queues.",
            primary_paradigm="event_driven",
            evidence_signals=signals,
            traits=traits,
        )

    # 5. Microservices-Based Application (3+ independent deployable app services in one repo/monorepo)
    if has_multi_service_topology:
        return SystemArchetype(
            archetype_id="microservices_ecosystem",
            display_label="Microservices Architecture",
            summary="A multi-service system splitting capabilities across independently deployable services communicating via HTTP/gRPC or messaging.",
            primary_paradigm="microservices",
            evidence_signals=signals,
            traits=traits,
        )

    # 6. CLI Tool / Reusable Library / SDK (no web endpoints, no frontend, no DB models)
    if (has_cli or (not has_backend_api and not has_frontend and not has_persistence and not has_data_ml)):
        return SystemArchetype(
            archetype_id="library_or_cli",
            display_label="CLI Tool / Reusable Library" if has_cli else "Software Library / Core Package",
            summary="A developer-facing CLI utility, SDK, or reusable software package centered on public interfaces, processing internals, and extensibility.",
            primary_paradigm="library_cli",
            evidence_signals=signals or [f"{total_mod_files} source modules across {subsystem_count} package(s)"],
            traits=traits,
        )

    # 7. Modular Monolith (with or without frontend / async workers)
    if subsystem_count >= 4 or (has_frontend and has_backend_api):
        if has_frontend and has_backend_api and has_messaging:
            label = "Full-Stack Modular Monolith with Async Workers"
        elif has_frontend and has_backend_api:
            label = "Full-Stack Modular Monolith"
        elif has_messaging:
            label = "Modular Monolith with Async Processing"
        else:
            label = "Modular Monolith"
        return SystemArchetype(
            archetype_id="modular_monolith",
            display_label=label,
            summary="A cohesive single-deployment codebase divided into well-defined internal modules or domain layers with clear boundaries.",
            primary_paradigm="modular_monolith",
            evidence_signals=signals,
            traits=traits,
        )

    # 8. Simple Monolithic Application
    return SystemArchetype(
        archetype_id="simple_monolith",
        display_label="Simple Monolithic Application",
        summary="A streamlined, single-process application unifying request handling, business logic, and data access in one compact codebase.",
        primary_paradigm="simple_monolith",
        evidence_signals=signals or [f"{total_mod_files} source file(s) in a single deployable unit"],
        traits=traits,
    )
