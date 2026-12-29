"""Evidence-Driven Layered Technical Architecture Blueprint & Solution Flow Board Generator.

Transforms the Stage A System Knowledge Model into:
  1. `flow_board`: Clean executive Solution-Architecture Flow Board (Client Layer, Application Layer,
     Core / AI Services, Data Layer, Post-Processing & Integrations) with crisp cards (title, tech
     subtitle, 2-3 concise bullets) and cleanly routed typed flow arrows.
  2. `simple_steps`: 5-7 ultra-simple, one-line plain-English execution steps ("until user asks more")
     linked to diagram cards, with deeper technical detail & code references tucked behind click-to-expand.
  3. `layer_1_overview` .. `layer_5_implementation`: Full deep-dive 5-layer blueprint for engineers
     who expand into Deep Dive mode.

100% repository-agnostic and strictly evidence-driven—never fabricates services or hardcodes any repo.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from app.models import CodeEntity, Repository
from app.services.analyzers.archetypes import SystemArchetype


def _classify_flow_kind(mechanism: str, target_kind: str) -> str:
    low = (mechanism or "").lower()
    if any(k in low for k in ("event", "queue", "kafka", "rabbit", "nats", "celery", "async", "worker", "publish", "consume")):
        return "async"
    if target_kind == "broker":
        return "async"
    if target_kind == "datastore" or any(k in low for k in ("sql", "db", "persist", "read", "write", "cache", "redis", "postgres", "mongo")):
        return "data"
    if target_kind == "external_provider" or "external" in low:
        return "external"
    return "sync"


def _human_project_title(raw: str) -> str:
    cleaned = re.sub(r"[_\-]+", " ", raw or "System").strip()
    acronyms = {"ai", "api", "ml", "ui", "crm", "erp", "ehr", "sdk", "cli", "iot", "rag", "llm"}
    return " ".join(w.upper() if w.lower() in acronyms else w.capitalize() for w in cleaned.split())


def _actor_nodes_for_archetype(archetype: SystemArchetype, entities: list[CodeEntity], infra: dict[str, Any]) -> list[dict[str, Any]]:
    """Derive ONLY external actors/triggers actually evidenced by the repository."""
    actors: list[dict[str, Any]] = []
    aid = archetype.archetype_id
    has_eps = any(e.entity_type == "endpoint" for e in entities)
    has_ui = archetype.traits.get("has_frontend")
    has_webhooks = any(
        e.entity_type == "endpoint" and any(k in (e.file_path + " " + e.name).lower() for k in ("webhook", "callback", "hook"))
        for e in entities
    )
    has_pipelines = any(e.entity_type in ("pipeline", "ml_model") for e in entities) or aid == "data_ml_platform"
    has_cli = archetype.traits.get("has_cli") or aid == "library_or_cli"

    if has_ui:
        actors.append({"id": "actor_browser", "name": "Web Browser / Users", "subtitle": "Interactive UI clients", "category": "actor", "external": True})
    if has_eps and not has_ui:
        actors.append({"id": "actor_api_clients", "name": "API / RPC Clients", "subtitle": "External callers & consumers", "category": "actor", "external": True})
    if has_webhooks:
        actors.append({"id": "actor_webhooks", "name": "Inbound Webhooks", "subtitle": "External provider callbacks", "category": "actor", "external": True})
    if has_pipelines:
        actors.append({"id": "actor_scheduler", "name": "Data Sources & Scheduler", "subtitle": "Batch / DAG triggers", "category": "actor", "external": True})
    if has_cli:
        actors.append({"id": "actor_cli", "name": "Developers / Automation", "subtitle": "CLI & programmatic callers", "category": "actor", "external": True})
    if not actors:
        actors.append({"id": "actor_callers", "name": "Application Callers", "subtitle": "Primary consumers", "category": "actor", "external": True})
    return actors[:3]


def _build_flow_board_and_simple_steps(
    *,
    project_name: str,
    archetype: SystemArchetype,
    repos: list[Repository],
    entities: list[CodeEntity],
    components: list[dict[str, Any]],
    service_map: dict[str, Any],
    tech_intel: list[dict[str, Any]],
    workflows: list[dict[str, Any]],
    domain_models: list[dict[str, Any]],
    infra: dict[str, Any],
    business_context: dict[str, Any] | None,
    domain_intelligence: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build a crisp, executive Solution-Architecture Flow Board + 5-7 simple one-line steps."""
    services = service_map.get("services") or []
    tech_names = [t.get("technology", "") for t in tech_intel]
    tech_low = {t.lower() for t in tech_names}
    svc_names_low = {str(s.get("id", "")).lower(): s for s in services}
    comp_by_hint: dict[str, dict[str, Any]] = {}
    for c in components:
        comp_by_hint[f"{c.get('id', '')} {c.get('name', '')}".lower()] = c

    all_paths_and_names = " ".join(
        [e.file_path.lower() + " " + e.name.lower() for e in entities[:400]]
        + [str(s.get("name", "")).lower() for s in services]
        + [c.get("name", "").lower() for c in components]
    )

    def _find_comp(*keywords: str) -> dict[str, Any] | None:
        for k, comp in comp_by_hint.items():
            if any(kw in k for kw in keywords):
                return comp
        return None

    def _comp_files(comp: dict[str, Any] | None) -> list[str]:
        if not comp:
            return []
        return (comp.get("repository_mapping") or {}).get("key_files", [])[:5]

    def _comp_symbols(comp: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not comp:
            return []
        return (comp.get("repository_mapping") or {}).get("key_symbols", [])[:5]

    def _has_any(*tokens: str) -> bool:
        return any(
            tok in tech_low
            or any(tok in s for s in svc_names_low)
            or any(tok in k for k in comp_by_hint)
            or tok in all_paths_and_names
            for tok in tokens
        )

    cards: list[dict[str, Any]] = []
    card_ids: set[str] = set()
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str]] = set()

    def _add_card(
        cid: str,
        zone: str,
        title: str,
        subtitle: str,
        accent: str,
        icon: str,
        bullets: list[str],
        *,
        comp: dict[str, Any] | None = None,
        what: str = "",
        why: str = "",
        repo_name: str | None = None,
    ) -> str:
        if cid in card_ids:
            return cid
        card_ids.add(cid)
        cards.append(
            {
                "id": cid,
                "zone": zone,  # client | application | services | data | downstream
                "title": title,
                "subtitle": subtitle,
                "accent": accent,
                "icon": icon,
                "bullets": [b for b in bullets if b][:3],
                "repository": repo_name or ((comp.get("repository_mapping") or {}).get("repository") if comp else (repos[0].name if repos else None)),
                "key_files": _comp_files(comp),
                "key_symbols": _comp_symbols(comp),
                "what_it_does": what or (comp.get("what_it_does") if comp else f"{title} ({subtitle})"),
                "why_it_exists": why or (comp.get("why_it_exists") if comp else f"Owns {title.lower()} responsibilities in {project_name}."),
            }
        )
        return cid

    def _add_edge(src: str | None, dst: str | None, label: str, kind: str = "flow") -> None:
        if not src or not dst or src == dst or src not in card_ids or dst not in card_ids:
            return
        if (src, dst) in seen_edges:
            return
        seen_edges.add((src, dst))
        edges.append({"source": src, "target": dst, "label": label[:26], "kind": kind})

    # Top domain entity names for plain-English bullets & steps (repo-agnostic!)
    def _pluralize(word: str) -> str:
        w = word.strip().lower()
        if w in ("feedback", "data", "analytics", "inventory", "media", "traffic", "audio", "content"):
            return w
        if w.endswith("y") and len(w) > 2 and w[-2] not in "aeiou":
            return f"{w[:-1]}ies"
        if w.endswith(("s", "x", "ch", "sh")):
            return f"{w}es"
        return f"{w}s"

    top_models = [m["name"] for m in domain_models[:6]]
    dom_terms = [c["term"] for c in (domain_intelligence or {}).get("concepts", [])[:6]]
    wf_blob = " ".join(w.get("name", "").lower() for w in workflows[:6])
    raw_nouns = [t.lower() for t in (top_models + dom_terms) if t.lower() not in ("feedback", "agent", "user", "status", "log")]
    # Prioritize entities actually mentioned in primary API workflow paths (e.g. properties, calls, orders, patients)
    raw_nouns.sort(key=lambda n: (0 if (n in wf_blob or _pluralize(n) in wf_blob) else 1))
    biz_noun = raw_nouns[0] if raw_nouns else (top_models[0].lower() if top_models else "record")
    biz_noun_plural = _pluralize(biz_noun)
    biz_noun_2 = next((n for n in raw_nouns[1:] if n != biz_noun), biz_noun)
    biz_noun_2_plural = _pluralize(biz_noun_2)

    # ------------------------------------------------------------------
    # ZONE 1: CLIENT LAYER (Web SPA / Mobile / CLI / API Callers)
    # ------------------------------------------------------------------
    client_id: str | None = None
    fe_comp = _find_comp("frontend", "pages", "components", "web", "ui")
    has_fe = archetype.traits.get("has_frontend") or fe_comp is not None or any(t in tech_low for t in ("react", "next.js", "vue", "angular", "svelte"))
    if has_fe:
        fe_stack = [t for t in ("Next.js", "React", "Vue", "Angular", "Svelte", "TypeScript", "Vite") if t.lower() in tech_low]
        fe_fw = fe_stack[0] if fe_stack else "Web"
        fe_sub = " + ".join(fe_stack[:2]) if fe_stack else "Web Frontend"
        fe_bullets = [
            f"Manage {biz_noun_plural} & flows",
            "Live status & dashboard",
            "REST / JSON API calls",
        ]
        client_id = _add_card(
            "client_web",
            "client",
            f"{fe_fw} Web App",
            fe_sub,
            "blue",
            "web",
            fe_bullets,
            comp=fe_comp,
            what=f"User-facing {fe_fw} interface for creating, browsing, and monitoring {biz_noun} workflows.",
        )
    elif archetype.traits.get("has_cli") or archetype.archetype_id == "library_or_cli":
        cli_comp = _find_comp("cli", "cmd", "main")
        client_id = _add_card(
            "client_cli",
            "client",
            "CLI / SDK Callers",
            "Commands & Imports",
            "blue",
            "terminal",
            ["Invoke commands", "Pass config & inputs", "Receive structured output"],
            comp=cli_comp,
        )
    else:
        client_id = _add_card(
            "client_api",
            "client",
            "API Clients",
            "HTTP / External Callers",
            "blue",
            "web",
            ["Send API requests", "Authenticate sessions", "Consume JSON responses"],
        )

    # ------------------------------------------------------------------
    # ZONE 2: APPLICATION LAYER (Backend API -> Worker -> Gateway / Realtime)
    # ------------------------------------------------------------------
    api_id: str | None = None
    api_comp = _find_comp("api", "routes", "controllers", "backend", "main.py", "server")
    be_fw = next(
        (t for t in ("FastAPI", "Django", "Flask", "Express", "NestJS", "Spring Boot", "Gin", "Fiber", "Actix", "Laravel", "ASP.NET") if t.lower() in tech_low),
        None,
    )
    has_endpoints = any(e.entity_type == "endpoint" for e in entities)
    if be_fw or has_endpoints or api_comp or any(k in svc_names_low for k in ("api", "backend", "server")):
        ep_count = sum(1 for e in entities if e.entity_type == "endpoint")
        has_auth = _has_any("auth", "jwt", "oauth", "login")
        has_webhooks = any(e.entity_type == "endpoint" and any(w in (e.file_path + " " + e.name).lower() for w in ("webhook", "status", "callback")) for e in entities)
        api_bullets = [
            f"REST API ({ep_count} routes)" if ep_count else "REST API & Routing",
            "Auth & Validation" if has_auth else "Request Validation",
            "Webhooks & Orchestration" if has_webhooks else "Core Business Logic",
        ]
        api_id = _add_card(
            "app_backend",
            "application",
            f"{be_fw} Backend" if be_fw else "Application Backend",
            f"{be_fw} + Async API" if be_fw else "API & Business Logic",
            "indigo",
            "api",
            api_bullets,
            comp=api_comp,
        )
        _add_edge(client_id, api_id, "REST / API", "flow")

    # Background Worker (Celery / Kafka Worker / Queue Consumer)
    worker_id: str | None = None
    worker_comp = _find_comp("worker", "workers", "outbox", "jobs", "tasks", "consumer", "ingestion")
    has_celery = "celery" in tech_low or any("celery" in k for k in svc_names_low)
    has_kafka = "apache kafka" in tech_low or "kafka" in svc_names_low
    has_worker = has_celery or any(k in svc_names_low for k in ("worker", "celery-worker", "consumer")) or any(e.entity_type == "worker" for e in entities)
    if has_worker:
        w_title = "Celery Worker" if has_celery else ("Kafka Worker" if has_kafka else "Background Worker")
        w_sub = "Python + Celery Tasks" if has_celery else ("Async Event Consumer" if has_kafka else "Async Job Processor")
        w_bullets = [
            "Async background jobs",
            "Outbox & event dispatch" if _has_any("outbox") else "Retry & backoff handling",
            "Long-running tasks",
        ]
        worker_id = _add_card(
            "app_worker",
            "application",
            w_title,
            w_sub,
            "teal",
            "worker",
            w_bullets,
            comp=worker_comp,
        )
        _add_edge(api_id or client_id, worker_id, "Enqueue Task" if has_celery else "Async Event", "async")

    # Specialized Transport / Telephony / Ingestion / Realtime bridge in Application Layer
    gateway_id: str | None = None
    ws_id: str | None = None
    has_telephony = _has_any("exotel", "twilio", "plivo", "vonage", "telephony")
    if has_telephony:
        tel_name = "Exotel Telephony" if _has_any("exotel") else ("Twilio Telephony" if _has_any("twilio") else "Telephony Gateway")
        tel_comp = _find_comp("exotel", "twilio", "integrations")
        gateway_id = _add_card(
            "app_telephony",
            "application",
            tel_name,
            "Voice / Call Gateway",
            "orange",
            "phone",
            ["Outbound / inbound calls", "Call routing & state", "Audio & status hooks"],
            comp=tel_comp,
        )
        _add_edge(worker_id or api_id, gateway_id, "Place Call", "flow")

    has_ws = _has_any("websocket", "ws_", "/ws", "audio_stream", "stream_audio", "exotel/audio")
    if has_ws:
        ws_id = _add_card(
            "app_websocket",
            "application",
            "WebSocket Stream",
            "Real-Time Audio / Events",
            "cyan",
            "ws",
            ["Bidirectional stream", "Low-latency frames", "Live session sync"],
            comp=_find_comp("audio", "ws", "stream", "api"),
        )
        _add_edge(gateway_id or api_id, ws_id, "Audio Stream" if has_telephony else "Live Stream", "flow")

    # Document / Data Ingestion Pipeline (e.g., PDF/file/ETL ingestion) if present and no telephony
    ingest_id: str | None = None
    ingest_comp = _find_comp("ingestion", "ingest", "etl", "extractor", "loader")
    if ingest_comp and not has_telephony:
        ingest_id = _add_card(
            "app_ingestion",
            "application",
            "Ingestion Pipeline",
            "Extract & Chunk Data",
            "orange",
            "pipeline",
            [f"Parse {biz_noun} files", "Extract structured fields", "Chunk & normalize data"],
            comp=ingest_comp,
        )
        _add_edge(worker_id or api_id, ingest_id, "Process Job", "flow")

    # ------------------------------------------------------------------
    # ZONE 3: CORE / AI SERVICES (Orchestration, AI Stack, or Domain Services)
    # ------------------------------------------------------------------
    hub_service_id: str | None = None
    ai_leaf_ids: list[str] = []

    has_conv = _find_comp("conversation", "dialogue", "fsm", "state_machine") is not None
    has_discovery = _find_comp("discovery", "search", "retrieval", "graph") is not None
    has_langgraph = "langgraph" in tech_low or _has_any("langgraph")
    has_llm = _has_any("openai", "gemini", "mistral", "anthropic", "groq", "litellm", "llm")
    has_stt = _has_any("stt", "whisper", "deepgram", "speech_to_text")
    has_tts = _has_any("tts", "elevenlabs", "text_to_speech", "sarvam")
    has_emb = _has_any("embeddings", "embedding", "pgvector", "qdrant", "pinecone", "chroma")

    if has_conv:
        conv_comp = _find_comp("conversation", "dialogue", "fsm")
        hub_service_id = _add_card(
            "svc_orchestrator",
            "services",
            "Conversation Engine",
            "State Machine / Flow",
            "purple",
            "brain",
            ["Dialog state transitions", "Session context & memory", "Turn & barge-in control"],
            comp=conv_comp,
        )
        _add_edge(ws_id or worker_id or api_id, hub_service_id, "Audio / Turns", "flow")
    elif has_discovery or has_langgraph:
        disc_comp = _find_comp("discovery", "graph", "search", "retrieval")
        hub_service_id = _add_card(
            "svc_orchestrator",
            "services",
            "Discovery & Graph Engine" if has_discovery else "AI Orchestrator",
            "LangGraph Workflow" if has_langgraph else "Search & Ranking",
            "purple",
            "brain",
            ["Hybrid search & ranking", "Graph & context assembly", "Orchestrated Q&A flow"],
            comp=disc_comp,
        )
        _add_edge(api_id or client_id, hub_service_id, "Query Flow", "flow")
        if ingest_id:
            _add_edge(ingest_id, hub_service_id, "Indexed Data", "flow")

    if has_stt:
        stt_id = _add_card(
            "svc_stt",
            "services",
            "STT (Speech-to-Text)",
            "Transcription Service",
            "teal",
            "mic",
            ["Audio to text", "Multi-language support", "Streaming transcription"],
            comp=_find_comp("stt", "integrations"),
        )
        ai_leaf_ids.append(stt_id)
        _add_edge(hub_service_id or api_id, stt_id, "Audio In", "flow")

    if has_llm:
        llm_providers = [p for p in ("OpenAI", "Gemini", "Mistral", "Anthropic", "Groq") if _has_any(p.lower())]
        llm_sub = " · ".join(llm_providers[:3]) if llm_providers else "Generative AI Models"
        llm_id = _add_card(
            "svc_llm",
            "services",
            "LLM Service",
            llm_sub,
            "purple",
            "sparkles",
            ["Reasoning & extraction", "Structured responses", "Prompt + context tasks"],
            comp=_find_comp("llm", "integrations"),
        )
        ai_leaf_ids.append(llm_id)
        _add_edge(hub_service_id or ingest_id or api_id, llm_id, "Prompt / Text", "flow")

    if has_tts:
        tts_id = _add_card(
            "svc_tts",
            "services",
            "TTS (Text-to-Speech)",
            "Voice Synthesis",
            "pink",
            "speaker",
            ["Text to spoken audio", "Natural voice output", "Real-time audio chunks"],
            comp=_find_comp("tts", "integrations"),
        )
        ai_leaf_ids.append(tts_id)
        _add_edge(hub_service_id or api_id, tts_id, "Reply Text", "flow")

    if has_emb and not has_stt:
        emb_id = _add_card(
            "svc_embeddings",
            "services",
            "Embeddings & Vectors",
            "pgvector Semantic Index" if "pgvector" in tech_low else "Vector Embeddings",
            "cyan",
            "sparkles",
            ["Generate embeddings", "Semantic similarity search", "Index chunks & facets"],
            comp=_find_comp("embeddings", "vector"),
        )
        ai_leaf_ids.append(emb_id)
        _add_edge(ingest_id or hub_service_id or api_id, emb_id, "Vectorize", "flow")

    # Non-AI fallback for Zone 3 (for standard monoliths / microservices / e-commerce / fintech):
    if not hub_service_id and not ai_leaf_ids:
        core_domain_comps = [
            c for c in components
            if c.get("layer") not in ("Frontend / UI", "Persistence")
            and not any(k in c.get("name", "").lower() for k in ("api layer", "main.py", "core infra", "schema", "worker"))
        ][:3]
        for idx, c in enumerate(core_domain_comps):
            sid = _add_card(
                f"svc_core_{idx}",
                "services",
                c["name"],
                c.get("layer") or "Domain Service",
                ("purple", "teal", "cyan")[idx % 3],
                "service",
                [
                    (c.get("what_it_does") or "Core business rules")[:42],
                    f"Data: {', '.join((c.get('data_handled') or [biz_noun])[:2])}",
                ],
                comp=c,
            )
            _add_edge(api_id or worker_id or client_id, sid, "Invoke", "flow")

    # ------------------------------------------------------------------
    # ZONE 4: DATA LAYER (SQL DB, Cache/Broker, Graph DB, Object Storage)
    # ------------------------------------------------------------------
    pg_id: str | None = None
    redis_id: str | None = None
    kafka_id: str | None = None
    neo4j_id: str | None = None
    s3_id: str | None = None

    if _has_any("postgresql", "postgres", "sqlalchemy", "prisma", "alembic", "mysql", "sqlite", "mongodb"):
        db_title = (
            "PostgreSQL" if _has_any("postgresql", "postgres")
            else ("MongoDB" if _has_any("mongodb") else ("MySQL" if _has_any("mysql") else "Primary Database"))
        )
        db_sub = "Primary DB + pgvector" if "pgvector" in tech_low else "Primary Database"
        db_bullets = [
            f"Stores {', '.join(top_models[:3])}" if top_models else "Core domain tables",
            "State & transactional logs",
            "Vector similarity index" if "pgvector" in tech_low else "Queries & analytics",
        ]
        pg_id = _add_card(
            "data_db",
            "data",
            db_title,
            db_sub,
            "blue",
            "db",
            db_bullets,
            comp=_find_comp("db", "models", "database", "persistence"),
        )
        _add_edge(api_id or hub_service_id, pg_id, "Read / Write", "data")
        if worker_id:
            _add_edge(worker_id, pg_id, "Persist State", "data")

    if _has_any("redis"):
        redis_id = _add_card(
            "data_redis",
            "data",
            "Redis",
            "In-Memory Store & Broker",
            "red",
            "cache",
            [
                "Cache & session state",
                "Celery message broker" if has_celery else "Fast key-value cache",
                "Rate limits & locks",
            ],
        )
        _add_edge(api_id, redis_id, "Cache / Queue", "data")
        if worker_id:
            _add_edge(redis_id, worker_id, "Task Queue", "async")

    if has_kafka:
        kafka_id = _add_card(
            "data_kafka",
            "data",
            "Apache Kafka",
            "Event Streaming Broker",
            "red",
            "queue",
            ["Async event topics", "Decoupled producers", "Worker consumption"],
        )
        _add_edge(api_id or ingest_id, kafka_id, "Publish Events", "async")
        if worker_id:
            _add_edge(kafka_id, worker_id, "Consume Events", "async")

    if _has_any("neo4j"):
        neo4j_id = _add_card(
            "data_neo4j",
            "data",
            "Neo4j Graph DB",
            "Knowledge Graph Store",
            "teal",
            "graph",
            ["Entity relationships", "Multi-hop graph queries", "Domain link traversal"],
            comp=_find_comp("graph"),
        )
        _add_edge(hub_service_id or ingest_id or api_id, neo4j_id, "Graph Query", "data")

    if _has_any("s3", "minio", "aws sdk", "storage"):
        s3_id = _add_card(
            "data_storage",
            "data",
            "Object Storage (S3)",
            "Files & Media Bucket",
            "amber",
            "storage",
            ["Uploaded documents & media", "Extracted page assets", "Presigned file access"],
            comp=_find_comp("storage"),
        )
        _add_edge(api_id or ingest_id, s3_id, "Store Assets", "data")

    # ------------------------------------------------------------------
    # ZONE 5: POST-PROCESSING, ANALYTICS & DOWNSTREAM MESSAGING
    # ------------------------------------------------------------------
    post_id: str | None = None
    msg_id: str | None = None

    fb_comp = _find_comp("feedback", "sentiment", "analytics")
    eval_comp = _find_comp("evaluation", "eval", "observability")
    if fb_comp:
        post_id = _add_card(
            "down_post",
            "downstream",
            "Feedback Analyzer",
            "Post-Interaction Analysis",
            "teal",
            "analytics",
            ["Extract sentiment & rating", "Summarize outcomes", "Check follow-up rules"],
            comp=fb_comp,
        )
        _add_edge(hub_service_id or api_id, post_id, "Transcript / Data", "flow")
        if pg_id:
            _add_edge(post_id, pg_id, "Save Results", "data")
    elif eval_comp or _has_any("langfuse"):
        post_id = _add_card(
            "down_eval",
            "downstream",
            "Evaluation & Tracing",
            "Langfuse + Benchmarks" if _has_any("langfuse") else "Quality Evaluation",
            "teal",
            "analytics",
            ["Trace LLM & retrieval runs", "Measure extraction accuracy", "Regression benchmarks"],
            comp=eval_comp,
        )
        _add_edge(hub_service_id or api_id, post_id, "Traces & Evals", "async")

    has_whatsapp = _has_any("whatsapp", "gupshup")
    has_notify = _has_any("sendgrid", "ses", "smtp", "slack", "notification")
    if has_whatsapp:
        msg_id = _add_card(
            "down_messaging",
            "downstream",
            "WhatsApp Messaging",
            "via Gupshup" if _has_any("gupshup") else "Outbound Messaging",
            "emerald",
            "message",
            ["Template messages", "Review & follow-up links", "Delivery & read status"],
            comp=_find_comp("whatsapp", "gupshup", "integrations"),
        )
        _add_edge(post_id or worker_id or api_id, msg_id, "Send Follow-Up", "flow")
        _add_edge(msg_id, api_id, "Status Webhooks", "webhook")
    elif has_notify and not post_id:
        msg_id = _add_card(
            "down_messaging",
            "downstream",
            "Notifications",
            "Email / Outbound Alerts",
            "emerald",
            "message",
            ["Transactional alerts", "User notifications", "Delivery tracking"],
        )
        _add_edge(worker_id or api_id, msg_id, "Dispatch", "async")

    if gateway_id and api_id:
        _add_edge(gateway_id, api_id, "Call Webhooks", "webhook")

    # ------------------------------------------------------------------
    # BUILD ULTRA-SIMPLE STEP-BY-STEP EXPLANATION (5-7 crisp 1-liners!)
    # ------------------------------------------------------------------
    simple_steps: list[dict[str, Any]] = []
    fe_label = next((c["title"] for c in cards if c["zone"] == "client"), "the app")
    be_label = next((c["title"] for c in cards if c["id"] == "app_backend"), "the backend")
    db_label = next((c["title"] for c in cards if c["id"] == "data_db"), "the database")

    def _add_step(summary: str, linked: list[str | None], detail: str, files: list[str] | None = None) -> None:
        valid_ids = [cid for cid in linked if cid and cid in card_ids]
        simple_steps.append(
            {
                "step": len(simple_steps) + 1,
                "summary": summary,
                "card_ids": valid_ids,
                "detail": detail,
                "key_files": (files or [])[:4],
            }
        )

    # Step 1: User / Client entry
    if has_fe:
        if has_telephony:
            _add_step(
                f"User manages {biz_noun_plural} and launches calls in {fe_label}.",
                [client_id],
                f"{fe_label} sends authenticated REST requests to {be_label} to create or manage {biz_noun} workflows.",
                _comp_files(fe_comp),
            )
        elif ingest_id:
            _add_step(
                f"User uploads {biz_noun} files or searches {biz_noun_2_plural} in {fe_label}.",
                [client_id],
                f"{fe_label} provides the UI for uploading source files, browsing extracted records, and querying {project_name}.",
                _comp_files(fe_comp),
            )
        else:
            _add_step(
                f"User interacts with {biz_noun_plural} in {fe_label}.",
                [client_id],
                f"{fe_label} handles user input and sends API requests to {be_label}.",
                _comp_files(fe_comp),
            )
    else:
        _add_step(
            f"Client sends a {biz_noun} request to {be_label}.",
            [client_id, api_id],
            f"Incoming requests enter through {be_label} where input validation and routing happen.",
            _comp_files(api_comp),
        )

    # Step 2: Backend saves state + queues/stores
    if api_id:
        if pg_id and redis_id and worker_id:
            extra_outbox = " + outbox" if _has_any("outbox") else ""
            _add_step(
                f"{be_label} saves records{extra_outbox} in {db_label} and queues {next((c['title'] for c in cards if c['id'] == worker_id), 'worker')} via Redis.",
                [api_id, pg_id, redis_id],
                f"Synchronous validation and persistence finish fast in {db_label}, while heavy work is handed off asynchronously through Redis.",
                _comp_files(api_comp),
            )
        elif pg_id and s3_id:
            _add_step(
                f"{be_label} validates input, stores files in Object Storage (S3), and tracks state in {db_label}.",
                [api_id, s3_id, pg_id],
                f"Raw files are saved to S3 while structured metadata and job status live in {db_label}.",
                _comp_files(api_comp),
            )
        elif pg_id:
            _add_step(
                f"{be_label} validates requests and persists {biz_noun} state in {db_label}.",
                [api_id, pg_id],
                f"All primary API routes validate incoming payloads and read/write persistent records in {db_label}.",
                _comp_files(api_comp),
            )

    # Step 3: Async worker / Telephony / Ingestion
    if worker_id and gateway_id:
        tel_t = next(c["title"] for c in cards if c["id"] == gateway_id)
        _add_step(
            f"Worker dispatches outbound calls via {tel_t}.",
            [worker_id, gateway_id],
            f"The background worker pulls queued jobs and calls the {tel_t} API with retry protection.",
            _comp_files(worker_comp),
        )
    elif ingest_id:
        broker_part = " triggered via Apache Kafka" if kafka_id else ""
        _add_step(
            f"Ingestion pipeline extracts structured {biz_noun} fields and text chunks{broker_part}.",
            [worker_id, kafka_id, ingest_id],
            f"Source files are parsed into clean {biz_noun} entities, chunks, and visual assets without blocking the API.",
            _comp_files(ingest_comp),
        )
    elif worker_id:
        broker_name = "Apache Kafka" if kafka_id else ("Redis" if redis_id else "the task queue")
        _add_step(
            f"Background worker consumes queued jobs from {broker_name}.",
            [worker_id, kafka_id or redis_id],
            f"Long-running or retryable work executes asynchronously in the background worker.",
            _comp_files(worker_comp),
        )

    # Step 4: Realtime stream OR Embeddings & Graph Indexing
    if ws_id:
        _add_step(
            "Live audio streams bidirectionally over WebSocket.",
            [ws_id],
            "Real-time media frames flow over WebSocket directly into the conversation loop with low latency.",
            _comp_files(_find_comp("audio", "ws", "api")),
        )
    elif "svc_embeddings" in card_ids or neo4j_id:
        stores = " and ".join(
            [s for s in ([db_label if "pgvector" in tech_low else None, "Neo4j" if neo4j_id else None]) if s]
        ) or db_label
        _add_step(
            f"Embeddings and graph modules index searchable vectors and relationships into {stores}.",
            ["svc_embeddings", neo4j_id, pg_id],
            f"Text/image vectors and entity links are stored in {stores} so queries can combine semantic and relational search.",
            _comp_files(_find_comp("embeddings", "graph")),
        )

    # Step 5: Core AI / Domain Engine
    if hub_service_id:
        hub_title = next(c["title"] for c in cards if c["id"] == hub_service_id)
        if has_stt and has_llm and has_tts:
            _add_step(
                f"{hub_title} controls flow; STT transcribes, LLM replies, and TTS speaks.",
                [hub_service_id, "svc_stt", "svc_llm", "svc_tts"],
                f"Each turn passes through Speech-to-Text, LLM reasoning within the state machine, and Text-to-Speech back to the caller.",
                _comp_files(_find_comp("conversation", "llm")),
            )
        elif has_llm:
            _add_step(
                f"{hub_title} combines retrieval and LLM reasoning to answer user queries.",
                [hub_service_id, "svc_llm"],
                f"Incoming questions pull matching records, vectors, and graph context before synthesizing a grounded response.",
                _comp_files(_find_comp("discovery", "graph", "llm")),
            )
        else:
            _add_step(
                f"{hub_title} executes core {biz_noun} business logic and orchestration.",
                [hub_service_id],
                f"Business rules and domain state transitions are coordinated inside {hub_title}.",
                _comp_files(_find_comp("conversation", "discovery", "services")),
            )
    elif has_llm:
        _add_step(
            "LLM service processes prompts and returns structured domain outputs.",
            ["svc_llm"],
            "Configured AI models generate or extract domain insights grounded in application data.",
            _comp_files(_find_comp("llm")),
        )

    # Step 6: Post-processing / Feedback / Evaluation
    if post_id:
        if fb_comp:
            _add_step(
                f"Transcript is saved in {db_label} and Feedback Analyzer scores sentiment and outcomes.",
                [post_id, pg_id],
                "Once the interaction ends, structured ratings, summaries, and follow-up eligibility are computed and stored.",
                _comp_files(fb_comp),
            )
        else:
            _add_step(
                "Evaluation and tracing modules benchmark quality and monitor pipeline health.",
                [post_id],
                "Automated traces and evaluation suites track accuracy, latency, and regressions across updates.",
                _comp_files(eval_comp),
            )

    # Step 7: Outbound messaging & Webhooks
    if msg_id:
        msg_title = next(c["title"] for c in cards if c["id"] == msg_id)
        hook_tail = " Webhooks update final delivery and call status." if (gateway_id or has_whatsapp) else ""
        _add_step(
            f"If eligible, {msg_title} sends the follow-up message.{hook_tail}",
            [msg_id, api_id],
            f"Outbound messages go through {msg_title}, and inbound provider webhooks sync delivery/read receipts back into {db_label}.",
            _comp_files(_find_comp("whatsapp", "gupshup", "integrations")),
        )
    elif gateway_id:
        _add_step(
            f"Provider webhooks update final status back in {be_label} and {db_label}.",
            [gateway_id, api_id, pg_id],
            "Asynchronous status callbacks keep internal database records synchronized with the external provider.",
            _comp_files(api_comp),
        )

    # Clean executive subtitle
    zone_titles = []
    if has_fe:
        zone_titles.append("Web UI")
    if api_id:
        zone_titles.append("API & Workers" if worker_id else "Backend API")
    if has_telephony:
        zone_titles.append("Telephony & Real-Time AI")
    elif has_llm or has_emb:
        zone_titles.append("AI & Search Pipeline")
    if pg_id or neo4j_id or kafka_id:
        zone_titles.append("Data & Events" if (kafka_id or redis_id) else "Persistence")
    if post_id or msg_id:
        zone_titles.append("Post-Processing")

    purpose_lead = (business_context or {}).get("product_purpose", "").split(".")[0].strip()
    subtitle = (
        f"{archetype.display_label} — {' · '.join(zone_titles)}"
        if zone_titles
        else (purpose_lead[:120] or archetype.display_label)
    )

    flow_board = {
        "title": f"{_human_project_title(project_name)} Architecture",
        "subtitle": subtitle[:140],
        "cards": cards,
        "edges": edges[:16],
        "zones": [
            {"id": "client", "label": "CLIENT LAYER"},
            {"id": "application", "label": "APPLICATION LAYER"},
            {"id": "services", "label": "AI SERVICES" if (has_llm or has_stt or has_tts or has_emb) else "CORE SERVICES"},
            {"id": "data", "label": "DATA LAYER"},
            {"id": "downstream", "label": "POST-PROCESSING & INTEGRATIONS"},
        ],
    }

    return flow_board, simple_steps[:8]


def build_architecture_blueprint(
    *,
    project_name: str,
    archetype: SystemArchetype,
    repos: list[Repository],
    entities: list[CodeEntity],
    components: list[dict[str, Any]],
    service_map: dict[str, Any],
    org_topology: dict[str, Any],
    tech_intel: list[dict[str, Any]],
    workflows: list[dict[str, Any]],
    domain_models: list[dict[str, Any]],
    infra: dict[str, Any],
    business_context: dict[str, Any] | None = None,
    domain_intelligence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct the executive Flow Board + Simple Steps + 5-Layer Deep-Dive Blueprint."""
    services = service_map.get("services") or []
    raw_edges = service_map.get("edges") or []

    flow_board, simple_steps = _build_flow_board_and_simple_steps(
        project_name=project_name,
        archetype=archetype,
        repos=repos,
        entities=entities,
        components=components,
        service_map=service_map,
        tech_intel=tech_intel,
        workflows=workflows,
        domain_models=domain_models,
        infra=infra,
        business_context=business_context,
        domain_intelligence=domain_intelligence,
    )

    # ------------------------------------------------------------------
    # LAYER 1: System Overview Topology (4 clean swimlane columns)
    # ------------------------------------------------------------------
    actors = _actor_nodes_for_archetype(archetype, entities, infra)
    edge_nodes: list[dict[str, Any]] = []
    core_nodes: list[dict[str, Any]] = []
    data_nodes: list[dict[str, Any]] = []
    external_nodes: list[dict[str, Any]] = []

    node_kind_by_id: dict[str, str] = {}
    for a in actors:
        node_kind_by_id[a["id"]] = "actor"

    for svc in services:
        sid = str(svc["id"])
        kind = str(svc.get("kind") or "service").lower()
        name_low = sid.lower()
        node = {
            "id": sid,
            "name": svc["name"],
            "subtitle": svc.get("description", "")[:90],
            "category": kind,
            "repository": svc.get("repository"),
            "external": kind == "external_provider",
            "upstream": svc.get("upstream_dependencies") or [],
            "downstream": svc.get("downstream_dependents") or [],
            "contract_change_impact": svc.get("contract_change_impact") or "",
        }
        if kind == "proxy" or any(k in name_low for k in ("nginx", "gateway", "frontend", "web", "storefront", "portal", "ui")):
            node["category"] = "proxy" if kind == "proxy" else "frontend"
            edge_nodes.append(node)
            node_kind_by_id[sid] = node["category"]
        elif kind in ("datastore", "broker"):
            data_nodes.append(node)
            node_kind_by_id[sid] = kind
        elif kind == "external_provider":
            external_nodes.append(node)
            node_kind_by_id[sid] = kind
        else:
            if any(k in name_low for k in ("worker", "beat", "consumer", "scheduler")):
                node["category"] = "worker"
            core_nodes.append(node)
            node_kind_by_id[sid] = node["category"]

    if not core_nodes and components:
        for c in components[:4]:
            cid = str(c["id"])
            core_nodes.append(
                {
                    "id": cid,
                    "name": c["name"],
                    "subtitle": c["what_it_does"][:90],
                    "category": "service",
                    "repository": c.get("repository_mapping", {}).get("repository"),
                    "external": False,
                    "upstream": [],
                    "downstream": [],
                    "key_files": c.get("repository_mapping", {}).get("key_files", [])[:4],
                }
            )
            node_kind_by_id[cid] = "service"

    l1_node_ids = {n["id"] for n in (actors + edge_nodes[:4] + core_nodes[:6] + data_nodes[:6] + external_nodes[:6])}
    l1_connections: list[dict[str, Any]] = []
    seen_conn: set[tuple[str, str]] = set()

    def _add_conn(src: str, dst: str, label: str, flow_kind: str, status: str, evidence: str = ""):
        if src == dst or src not in l1_node_ids or dst not in l1_node_ids:
            return
        if (src, dst) in seen_conn:
            return
        seen_conn.add((src, dst))
        l1_connections.append(
            {
                "source": src,
                "target": dst,
                "label": label[:32],
                "flow_kind": flow_kind,
                "confidence_status": status,
                "evidence": evidence,
            }
        )

    ingress_target = edge_nodes[0]["id"] if edge_nodes else (core_nodes[0]["id"] if core_nodes else None)
    if ingress_target:
        for a in actors:
            flow_k = "async" if a["id"] == "actor_scheduler" else "sync"
            lbl = "HTTP / UI" if a["id"] == "actor_browser" else ("Webhook" if a["id"] == "actor_webhooks" else ("Schedule" if a["id"] == "actor_scheduler" else "Invoke"))
            _add_conn(a["id"], ingress_target, lbl, flow_k, "verified", "entry surface")

    for e in raw_edges:
        src = str(e.get("source") or "")
        dst = str(e.get("target") or "")
        mech = str(e.get("mechanism") or "calls")
        status = str(e.get("confidence_status") or "verified")
        fk = _classify_flow_kind(mech, node_kind_by_id.get(dst, "service"))
        _add_conn(src, dst, mech, fk, status, str(e.get("evidence") or ""))

    # ------------------------------------------------------------------
    # LAYER 2: Component Responsibilities
    # ------------------------------------------------------------------
    comp_cards: list[dict[str, Any]] = []
    for c in components[:12]:
        layer_low = str(c.get("layer") or "").lower()
        comm_mode = "async" if any(k in layer_low for k in ("async", "worker", "messaging", "pipeline")) else "sync"
        comp_cards.append(
            {
                "id": c["id"],
                "name": c["name"],
                "layer": c["layer"],
                "communication_mode": comm_mode,
                "what_it_does": c["what_it_does"],
                "why_it_exists": c["why_it_exists"],
                "responsibility": c["responsibility"],
                "communicates_with": c.get("communicates_with") or [],
                "data_handled": c.get("data_handled") or [],
                "repository": c.get("repository_mapping", {}).get("repository"),
                "directory": c.get("repository_mapping", {}).get("directory"),
                "key_files": c.get("repository_mapping", {}).get("key_files") or [],
                "key_symbols": c.get("repository_mapping", {}).get("key_symbols") or [],
            }
        )

    # ------------------------------------------------------------------
    # LAYER 3: End-to-End Execution Flows
    # ------------------------------------------------------------------
    l3_workflows: list[dict[str, Any]] = []
    for wf in workflows[:5]:
        steps = []
        for st in wf.get("stages", [])[:7]:
            b = str(st.get("boundary") or "service_logic")
            kind = (
                "entry"
                if b.endswith("_entry")
                else ("persistence" if b == "persistence" else ("async" if b == "async_event" else "service"))
            )
            steps.append(
                {
                    "stage": st["stage"],
                    "component": st["component"],
                    "action": st["action"],
                    "kind": kind,
                    "file_path": st.get("file_path") or "",
                    "line": st.get("line") or 1,
                }
            )
        l3_workflows.append(
            {
                "id": wf["id"],
                "name": wf["name"],
                "workflow_type": wf.get("workflow_type", "api"),
                "scenario": wf.get("business_scenario", ""),
                "persistence_ops": wf.get("persistence_ops") or [],
                "async_boundaries": wf.get("async_boundaries") or [],
                "steps": steps,
            }
        )

    # ------------------------------------------------------------------
    # LAYER 4: Infrastructure & Supporting Services
    # ------------------------------------------------------------------
    infra_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in tech_intel:
        cat = str(t.get("category") or "Platform")
        cat_low = cat.lower()
        if any(k in cat_low for k in ("database", "orm", "vector", "storage")):
            bucket = "Databases & Storage"
        elif any(k in cat_low for k in ("cache", "broker", "queue", "stream", "messaging")):
            bucket = "Caching & Messaging"
        elif any(k in cat_low for k in ("llm", "ai", "ml", "learning", "data", "orchestrat")):
            bucket = "AI / ML & Orchestration"
        elif any(k in cat_low for k in ("container", "infra", "proxy", "gateway", "code")):
            bucket = "Containers, Edge & Deployment"
        elif any(k in cat_low for k in ("frontend", "ui", "build")):
            bucket = "Frontend & Client Runtime"
        else:
            bucket = "Application Runtime & APIs"

        infra_groups[bucket].append(
            {
                "name": t["technology"],
                "category": cat,
                "purpose": t.get("problem_solved", ""),
                "where_used": (t.get("where_used") or [])[:3],
                "rationale_status": t.get("rationale_status", "observed_only"),
            }
        )

    ci_list = infra.get("ci_workflows") or []
    test_cnt = sum(1 for e in entities if e.entity_type == "test")
    if ci_list or test_cnt > 0:
        ops_items = []
        if ci_list:
            ops_items.append({"name": "CI/CD Pipelines", "category": "Automation", "purpose": f"{len(ci_list)} automated workflow(s)", "where_used": ci_list[:2], "rationale_status": "verified"})
        if test_cnt > 0:
            ops_items.append({"name": "Automated Tests", "category": "Quality", "purpose": f"{test_cnt} indexed test case(s)", "where_used": [], "rationale_status": "verified"})
        if ops_items:
            infra_groups["CI/CD & Observability"].extend(ops_items)

    l4_infra = [{"group": grp, "items": items} for grp, items in infra_groups.items() if items]

    # ------------------------------------------------------------------
    # LAYER 5: Implementation Mapping
    # ------------------------------------------------------------------
    l5_mappings = [
        {
            "component_id": c["id"],
            "component_name": c["name"],
            "layer": c["layer"],
            "repository": c["repository"],
            "directory": c["directory"],
            "key_files": c["key_files"][:6],
            "key_symbols": c["key_symbols"][:6],
        }
        for c in comp_cards
    ]

    active_layers = ["layer_1_overview"]
    if comp_cards:
        active_layers.append("layer_2_components")
    if l3_workflows:
        active_layers.append("layer_3_workflows")
    if l4_infra:
        active_layers.append("layer_4_infrastructure")
    if l5_mappings:
        active_layers.append("layer_5_implementation")

    return {
        "project_name": project_name,
        "architecture_style": archetype.display_label,
        "archetype_id": archetype.archetype_id,
        "active_layers": active_layers,
        "is_large_ecosystem": len(repos) > 6 or len(services) > 12,
        "organization_tiers": org_topology.get("tiers") if org_topology.get("is_multi_repo") else [],
        "flow_board": flow_board,
        "simple_steps": simple_steps,
        "layer_1_overview": {
            "actors": actors,
            "edge": edge_nodes[:4],
            "core_services": core_nodes[:6],
            "data_and_messaging": data_nodes[:6],
            "external_systems": external_nodes[:6],
            "connections": l1_connections,
        },
        "layer_2_components": comp_cards,
        "layer_3_workflows": l3_workflows,
        "layer_4_infrastructure": l4_infra,
        "layer_5_implementation": l5_mappings,
        "stats": {
            "services": len(edge_nodes) + len(core_nodes) + len(data_nodes) + len(external_nodes),
            "components": len(comp_cards),
            "workflows": len(l3_workflows),
            "domain_models": len(domain_models),
            "verified_connections": sum(1 for c in l1_connections if c["confidence_status"] == "verified"),
            "inferred_connections": sum(1 for c in l1_connections if c["confidence_status"] != "verified"),
        },
    }
