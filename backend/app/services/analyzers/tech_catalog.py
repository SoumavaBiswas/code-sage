"""Extensible Technology & Infrastructure Intelligence Registry.

Provides 9-part contextual intelligence for well-known technologies across web, backend,
distributed systems, frontend, data engineering, ML/AI, and cloud infrastructure—AND
gracefully synthesizes grounded intelligence for ANY unknown/custom technology discovered
in a repository (never silently dropping unfamiliar technologies).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TechnologyProfile:
    name: str
    category: str
    general_problem: str
    why_selected: str
    benefits: list[str]
    limitations: list[str]
    trade_offs: str
    alternatives: list[str]
    potential_improvements: str


_TECH_REGISTRY: dict[str, TechnologyProfile] = {}


def register_technology_profile(profile: TechnologyProfile) -> TechnologyProfile:
    _TECH_REGISTRY[profile.name.lower()] = profile
    return profile


def _seed_builtin_profiles() -> None:
    builtins = [
        # Databases & Storage
        TechnologyProfile(
            name="PostgreSQL",
            category="Relational Database",
            general_problem="Durable ACID relational storage for structured entities and referential integrity.",
            why_selected="Strong transactional consistency, relational joins, JSONB flexibility, and mature migration ecosystems.",
            benefits=["ACID transactions for multi-step writes", "Foreign-key integrity across linked records", "Rich indexing, JSONB, and extension ecosystem"],
            limitations=["Vertical write-scaling limits at extreme throughput", "Zero-downtime schema migrations require discipline"],
            trade_offs="Prioritizes strong consistency and relational integrity over schema-less horizontal sharding.",
            alternatives=["MySQL / MariaDB", "MongoDB (document model)", "CockroachDB (distributed SQL)"],
            potential_improvements="Verify composite indexes on high-cardinality filter/join columns and bounded connection pooling.",
        ),
        TechnologyProfile(
            name="MongoDB",
            category="Document Database",
            general_problem="Flexible schema document persistence for nested aggregates and rapidly evolving payloads.",
            why_selected="Stores hierarchical documents naturally without rigid relational joins or frequent table migrations.",
            benefits=["Flexible schema evolution", "Horizontal sharding support", "Natural JSON/document representation"],
            limitations=["Cross-collection joins and multi-document transactions carry extra overhead", "Schema drift if validation is lax"],
            trade_offs="Trades strict relational normalization for document locality and schema agility.",
            alternatives=["PostgreSQL JSONB", "DynamoDB", "Couchbase"],
            potential_improvements="Enforce schema validation rules at application/DB boundaries and verify indexes on query paths.",
        ),
        TechnologyProfile(
            name="DuckDB",
            category="Analytical Database",
            general_problem="In-process columnar OLAP SQL analytics over Parquet/CSV/local datasets.",
            why_selected="Executes vectorized analytical queries locally with zero server management overhead.",
            benefits=["Fast columnar aggregations", "Direct querying over Parquet/object storage", "Zero external daemon required"],
            limitations=["Single-writer concurrency model not meant for high-concurrency OLTP web traffic"],
            trade_offs="Optimizes local analytical speed and simplicity over multi-node distributed OLTP.",
            alternatives=["ClickHouse", "Snowflake / BigQuery", "Polars"],
            potential_improvements="Partition large Parquet datasets by date/key to keep analytical scans fast.",
        ),
        TechnologyProfile(
            name="Redis",
            category="Cache / In-Memory Store",
            general_problem="Low-latency in-memory caching, ephemeral coordination, rate limiting, and lightweight brokering.",
            why_selected="Offloads hot reads, session state, locks, or task queues from primary disk-backed databases.",
            benefits=["Sub-millisecond reads/writes", "Native TTL expiration and atomic counters", "Versatile data structures (streams, sorted sets, pub/sub)"],
            limitations=["Memory-bound capacity and volatile unless persistence is tuned", "Adds an extra networked failure domain"],
            trade_offs="Trades durable relational querying for ultra-low latency ephemeral state.",
            alternatives=["PostgreSQL UNLOGGED / LISTEN-NOTIFY", "Memcached", "RabbitMQ / Kafka (for durable messaging)"],
            potential_improvements="Confirm explicit TTLs on cached keys and graceful fallback behavior when Redis is unreachable.",
        ),
        TechnologyProfile(
            name="pgvector",
            category="Vector Search",
            general_problem="Semantic similarity search co-located with relational data inside PostgreSQL.",
            why_selected="Avoids operating a separate vector database while supporting transactional joins with relational filters.",
            benefits=["Single database operational footprint", "Transactional consistency between records and embeddings"],
            limitations=["Specialized vector databases can outperform at tens of millions of high-dimensional vectors"],
            trade_offs="Optimizes operational simplicity and relational filtering over extreme billion-scale vector throughput.",
            alternatives=["Qdrant", "Milvus", "Pinecone", "OpenSearch"],
            potential_improvements="Ensure HNSW or IVFFlat vector indexes are configured as corpus size grows.",
        ),
        # Messaging, Streaming & Async Workers
        TechnologyProfile(
            name="Apache Kafka",
            category="Event Streaming Platform",
            general_problem="Durable, high-throughput, decoupled event streaming between independent producers and consumers.",
            why_selected="Enables independent services to consume and replay event logs without tight synchronous coupling.",
            benefits=["Durable append-only log with replayability", "Horizontal consumer-group scaling", "Strong producer-consumer decoupling"],
            limitations=["Significant operational footprint compared to simple queues", "Requires schema governance and idempotent consumers"],
            trade_offs="Trades operational simplicity for high-scale durability, ordering per partition, and multi-consumer replay.",
            alternatives=["NATS JetStream", "RabbitMQ", "Redis Streams", "Cloud Pub/Sub / SQS+SNS"],
            potential_improvements="Enforce versioned event schemas, partition-key discipline, and dead-letter topics for poison-pill events.",
        ),
        TechnologyProfile(
            name="RabbitMQ",
            category="Message Broker",
            general_problem="Reliable asynchronous task/event routing with flexible exchanges, queues, and acknowledgments.",
            why_selected="Decouples producers from consumers with built-in routing keys, retries, and dead-letter queues.",
            benefits=["Flexible routing topologies (direct, topic, fanout)", "Mature ack/nack and dead-letter semantics"],
            limitations=["Not designed as a long-term replayable event log like Kafka"],
            trade_offs="Prioritizes flexible message routing and delivery guarantees over long-term log replay.",
            alternatives=["Apache Kafka", "NATS", "Redis Streams / BullMQ", "Amazon SQS"],
            potential_improvements="Ensure consumer prefetch limits, manual acks, and dead-letter queues are configured consistently.",
        ),
        TechnologyProfile(
            name="NATS",
            category="Cloud-Native Messaging",
            general_problem="Ultra-lightweight pub/sub, request-reply, and durable JetStream messaging between microservices.",
            why_selected="Minimal operational overhead and sub-millisecond subject-based routing for distributed services.",
            benefits=["Tiny resource footprint", "Simple subject hierarchy & JetStream persistence"],
            limitations=["Smaller ecosystem than Kafka for heavy stream-processing analytics"],
            trade_offs="Prioritizes operational simplicity and speed over heavy stream-analytics ecosystems.",
            alternatives=["Apache Kafka", "RabbitMQ", "gRPC"],
            potential_improvements="Use JetStream durable consumers and explicit ack-wait timeouts for critical workflows.",
        ),
        TechnologyProfile(
            name="Celery",
            category="Background Job Queue",
            general_problem="Executing slow, retryable, or scheduled background tasks outside synchronous request handlers.",
            why_selected="Keeps interactive requests responsive while scaling background workers independently.",
            benefits=["Built-in retry/backoff and periodic scheduling", "Independent worker scaling"],
            limitations=["Requires broker monitoring and idempotent task design for at-least-once delivery"],
            trade_offs="Adds async operational complexity and eventual consistency to avoid blocking user requests.",
            alternatives=["In-process background tasks (simpler, non-durable)", "Temporal / Prefect", "Kafka/RabbitMQ consumers"],
            potential_improvements="Enforce task time limits, bounded retries, `acks_late`, and idempotency checks.",
        ),
        TechnologyProfile(
            name="BullMQ",
            category="Background Job Queue",
            general_problem="Redis-backed asynchronous job queuing, scheduling, and flow orchestration for Node.js/TypeScript.",
            why_selected="Provides typed job queues, retries, rate limiting, and worker concurrency natively in TypeScript.",
            benefits=["Strong TypeScript ergonomics", "Built-in delayed jobs, retries, and parent-child flows"],
            limitations=["Tied to Redis memory and persistence characteristics"],
            trade_offs="Simpler than running Kafka/RabbitMQ while inheriting Redis operational boundaries.",
            alternatives=["RabbitMQ (amqplib)", "Temporal", "Apache Kafka"],
            potential_improvements="Configure stalled-job handling, bounded attempts, and dead-letter retention policies.",
        ),
        # Backend & API Frameworks
        TechnologyProfile(
            name="FastAPI",
            category="Backend Web Framework",
            general_problem="High-performance Python HTTP/WebSocket APIs with typed validation and dependency injection.",
            why_selected="Async ASGI execution, Pydantic validation, clean dependency injection, and auto-generated OpenAPI specs.",
            benefits=["Native async I/O", "Automatic schema validation & API docs", "Composable dependency injection"],
            limitations=["Less opinionated project layout than Django", "Blocking calls in async routes can stall the event loop"],
            trade_offs="Prioritizes speed, explicit typing, and composition over batteries-included conventions.",
            alternatives=["Django / DRF", "Flask", "Litestar", "Go Gin / Node Fastify"],
            potential_improvements="Verify blocking I/O does not run directly on async event loops and keep route handlers thin.",
        ),
        TechnologyProfile(
            name="Flask",
            category="Backend Web Framework",
            general_problem="Lightweight, unopinionated Python HTTP routing and WSGI web application structure.",
            why_selected="Minimal boilerplate for simple services or modular Blueprint-based web apps.",
            benefits=["Very low learning curve", "Minimal abstraction overhead", "Huge extension ecosystem"],
            limitations=["Manual wiring for validation, async I/O, and OpenAPI docs"],
            trade_offs="Prioritizes simplicity and explicit control over built-in validation and async primitives.",
            alternatives=["FastAPI", "Django", "Quart"],
            potential_improvements="Ensure consistent request validation and structured error responses across blueprints.",
        ),
        TechnologyProfile(
            name="Django",
            category="Full-Stack Backend Framework",
            general_problem="Batteries-included Python web development with integrated ORM, migrations, auth, and admin.",
            why_selected="Accelerates delivery of relational business applications with standardized conventions.",
            benefits=["Integrated ORM, migrations, auth, and admin", "Strong security defaults"],
            limitations=["Tighter coupling to Django conventions and ORM idioms"],
            trade_offs="Trades micro-framework flexibility for cohesive batteries-included productivity.",
            alternatives=["FastAPI + SQLAlchemy", "Rails", "Spring Boot"],
            potential_improvements="Keep domain logic in explicit service modules rather than fat views or signals.",
        ),
        TechnologyProfile(
            name="Express.js",
            category="Backend Web Framework",
            general_problem="Minimal HTTP routing and middleware pipeline for Node.js services.",
            why_selected="Ubiquitous Node.js middleware model with massive ecosystem familiarity.",
            benefits=["Simple middleware composition", "Huge ecosystem and low friction"],
            limitations=["No built-in schema validation or opinionated architecture", "Async error handling needs discipline"],
            trade_offs="Prioritizes minimal core and flexibility over built-in type safety and structure.",
            alternatives=["Fastify", "NestJS", "Hono"],
            potential_improvements="Centralize error-handling middleware and enforce runtime request schema validation (Zod/Joi).",
        ),
        TechnologyProfile(
            name="Fastify",
            category="Backend Web Framework",
            general_problem="High-throughput Node.js HTTP services with JSON Schema validation and plugin encapsulation.",
            why_selected="Lower overhead than Express with built-in schema serialization and structured logging.",
            benefits=["High throughput", "Built-in schema validation and plugin scoping"],
            limitations=["Smaller legacy middleware ecosystem than Express"],
            trade_offs="Balances performance and structure over Express's older middleware conventions.",
            alternatives=["Express.js", "NestJS", "Hono"],
            potential_improvements="Share JSON/TypeBox schemas across route validation and API client types.",
        ),
        TechnologyProfile(
            name="NestJS",
            category="Backend Web Framework",
            general_problem="Structured, modular TypeScript server architecture with built-in dependency injection.",
            why_selected="Enforces consistent module/controller/service boundaries across larger TypeScript backend teams.",
            benefits=["First-class DI & modularity", "Supports REST, GraphQL, gRPC, and microservices uniformly"],
            limitations=["Higher boilerplate and decorator abstraction for very small services"],
            trade_offs="Trades minimal boilerplate for enterprise-grade architectural consistency.",
            alternatives=["Fastify", "Express.js", "Spring Boot"],
            potential_improvements="Keep module boundaries acyclic and avoid bloated shared modules.",
        ),
        TechnologyProfile(
            name="Go Gin",
            category="Backend Web Framework",
            general_problem="High-concurrency, low-latency Go HTTP API routing and middleware.",
            why_selected="Combines Go's compiled performance and goroutine concurrency with ergonomic HTTP routing.",
            benefits=["Low memory footprint & fast execution", "Simple single-binary deployment"],
            limitations=["Less built-in structure than full enterprise frameworks"],
            trade_offs="Prioritizes runtime efficiency and simplicity over framework magic.",
            alternatives=["Go net/http (stdlib)", "Go Chi", "Go Fiber", "Rust Axum"],
            potential_improvements="Propagate `context.Context` deadlines/cancellations consistently from handlers down to DB/RPC calls.",
        ),
        TechnologyProfile(
            name="Spring Boot",
            category="Enterprise Backend Framework",
            general_problem="Production-ready JVM services with auto-configuration, DI, security, and observability.",
            why_selected="Battle-tested enterprise ecosystem for complex domains, transactions, and messaging.",
            benefits=["Mature DI, declarative transactions, and Spring ecosystem", "Strong production observability (Actuator)"],
            limitations=["Higher memory footprint and startup time compared to Go/Rust"],
            trade_offs="Trades lightweight binary footprint for comprehensive enterprise conventions and tooling.",
            alternatives=["Quarkus", "Micronaut", "Go / .NET Core"],
            potential_improvements="Watch lazy JPA fetching boundaries and keep service interfaces focused.",
        ),
        TechnologyProfile(
            name="Axum",
            category="Backend Web Framework",
            general_problem="Type-safe, high-throughput async HTTP services in Rust on top of Tokio and Tower.",
            why_selected="Combines memory safety, predictable tail latency, and composable Tower middleware.",
            benefits=["Zero-cost abstractions & predictable latency", "Compile-time extractor type safety"],
            limitations=["Steeper onboarding curve and slower compile times than dynamic languages"],
            trade_offs="Trades rapid scripting iteration for compile-time correctness and extreme runtime efficiency.",
            alternatives=["Actix Web", "Go Gin", "Fastify"],
            potential_improvements="Standardize Tower timeout, rate-limit, and tracing middleware layers across routes.",
        ),
        TechnologyProfile(
            name="gRPC",
            category="RPC / Inter-Service Protocol",
            general_problem="Strongly typed, low-latency binary RPC and streaming between distributed services.",
            why_selected="Protobuf contracts prevent schema drift across polyglot microservices and improve serialization speed.",
            benefits=["Strict cross-language `.proto` contracts", "HTTP/2 multiplexing and bi-directional streaming"],
            limitations=["Not directly human-readable like JSON; requires browser proxy (gRPC-Web) for web clients"],
            trade_offs="Trades browser-native simplicity for strict contracts and high-efficiency inter-service communication.",
            alternatives=["REST + OpenAPI", "GraphQL", "Async event streaming (Kafka)"],
            potential_improvements="Enforce backward-compatible `.proto` evolution rules and per-RPC deadlines.",
        ),
        TechnologyProfile(
            name="GraphQL",
            category="API Query Layer",
            general_problem="Flexible client-driven API querying and schema federation over domain graphs.",
            why_selected="Eliminates over-fetching and under-fetching across rich frontend clients.",
            benefits=["Strongly typed schema", "Single endpoint tailored to diverse UI views"],
            limitations=["N+1 resolver pitfalls and HTTP caching complexity"],
            trade_offs="Shifts query flexibility to clients at the cost of resolver complexity and query-depth governance.",
            alternatives=["REST / OpenAPI", "tRPC", "gRPC"],
            potential_improvements="Enforce DataLoader batching, query depth limits, and persisted queries in production.",
        ),
        TechnologyProfile(
            name="SQLAlchemy ORM",
            category="Persistence / ORM",
            general_problem="Mapping application models to relational tables and managing unit-of-work transactions.",
            why_selected="Explicit session lifecycle control, parameterized queries, and Alembic migration integration.",
            benefits=["Explicit transaction control", "Composable queries & SQL injection safety"],
            limitations=["N+1 lazy-loading pitfalls if relationship loading strategies aren't explicit"],
            trade_offs="Adds ORM abstraction overhead in exchange for maintainability and portable migrations.",
            alternatives=["Raw SQL / psycopg", "Django ORM", "Prisma (TS)", "GORM (Go)"],
            potential_improvements="Audit eager-loading (`selectinload`/`joinedload`) on list queries and explicit rollback boundaries.",
        ),
        TechnologyProfile(
            name="Prisma",
            category="Persistence / ORM",
            general_problem="Type-safe schema-first relational persistence and migrations for TypeScript/Node.js.",
            why_selected="Generates end-to-end TypeScript types directly from `schema.prisma`.",
            benefits=["Compile-time query type safety", "Readable declarative schema and migrations"],
            limitations=["Complex analytical SQL queries still require raw SQL escape hatches"],
            trade_offs="Prioritizes developer ergonomics and type safety over fine-grained SQL generation control.",
            alternatives=["Drizzle ORM", "TypeORM", "Knex / raw SQL"],
            potential_improvements="Monitor generated SQL query plans on nested includes to prevent over-fetching.",
        ),
        # Frontend Frameworks & State
        TechnologyProfile(
            name="React",
            category="Frontend UI Library",
            general_problem="Declarative, component-driven interactive user interfaces.",
            why_selected="Composable component tree, strong TypeScript support, and mature UI/state ecosystem.",
            benefits=["Reusable component architecture", "Huge ecosystem and hiring familiarity"],
            limitations=["State management and re-render performance require discipline as apps scale"],
            trade_offs="Prioritizes rich client interactivity over minimal server-rendered HTML.",
            alternatives=["Vue.js", "Svelte", "Angular", "HTMX"],
            potential_improvements="Keep server-state fetching separate from local UI state and isolate API contracts cleanly.",
        ),
        TechnologyProfile(
            name="Next.js",
            category="Full-Stack Frontend Framework",
            general_problem="Structured routing, SSR/SSG/RSC rendering, and production bundling for React applications.",
            why_selected="Provides file-based routing, server/client boundaries, and built-in performance optimizations.",
            benefits=["Unified routing and bundling", "Server rendering & SEO/initial-load performance"],
            limitations=["Caching and Server vs Client Component boundaries add conceptual complexity"],
            trade_offs="Accepts framework conventions in exchange for production routing and rendering features.",
            alternatives=["Vite + React SPA", "Remix / React Router", "Astro"],
            potential_improvements="Keep client bundles lean by dynamically importing heavy charting/editor widgets.",
        ),
        TechnologyProfile(
            name="Vite",
            category="Frontend Build Tool",
            general_problem="Fast native-ESM development server and optimized Rollup production bundling.",
            why_selected="Near-instant HMR and minimal build configuration for SPA frontends.",
            benefits=["Very fast dev feedback loop", "Clean static production bundles"],
            limitations=["Client-only by default (no built-in SSR)"],
            trade_offs="Simpler static hosting model in exchange for no out-of-the-box SSR.",
            alternatives=["Next.js", "Astro", "Webpack / Rspack"],
            potential_improvements="Verify route-level code splitting so initial page loads stay small.",
        ),
        TechnologyProfile(
            name="Vue.js",
            category="Frontend UI Framework",
            general_problem="Progressive reactive UI components and single-file component authoring.",
            why_selected="Approachable template syntax with built-in fine-grained reactivity.",
            benefits=["Clean single-file components", "Cohesive official routing & state ecosystem (Pinia)"],
            limitations=["Smaller third-party enterprise UI ecosystem than React"],
            trade_offs="Balances structure and simplicity over React's unopinionated flexibility.",
            alternatives=["React", "Svelte", "Angular"],
            potential_improvements="Enforce TypeScript across props/emits and modularize composables.",
        ),
        TechnologyProfile(
            name="TanStack Query",
            category="Frontend Server-State Management",
            general_problem="Declarative API data fetching, caching, background revalidation, and optimistic updates.",
            why_selected="Eliminates brittle manual `useEffect` fetch boilerplate and stale client cache bugs.",
            benefits=["Automatic caching, deduplication, and retries", "Clean separation of server state vs UI state"],
            limitations=["Requires disciplined query-key naming and invalidation strategy"],
            trade_offs="Adds library conventions to eliminate ad-hoc async state management bugs.",
            alternatives=["SWR", "RTK Query", "Apollo Client"],
            potential_improvements="Centralize query keys in a typed factory to prevent missed cache invalidations.",
        ),
        TechnologyProfile(
            name="Zustand",
            category="Frontend State Management",
            general_problem="Lightweight client-side global state management without heavy boilerplate.",
            why_selected="Provides hook-based selective subscriptions with minimal bundle size.",
            benefits=["Minimal boilerplate", "Fine-grained selector subscriptions prevent unnecessary re-renders"],
            limitations=["Less rigid structure than Redux Toolkit on very large teams"],
            trade_offs="Prioritizes ergonomics and simplicity over strict action/reducer ceremony.",
            alternatives=["Redux Toolkit", "Jotai", "React Context"],
            potential_improvements="Split stores by UI domain and avoid mixing raw server cache into client stores.",
        ),
        # Data Engineering & ML/AI Platforms
        TechnologyProfile(
            name="Apache Airflow",
            category="Workflow / Data Orchestrator",
            general_problem="Scheduling, dependency tracking, retries, and backfilling for batch data/ML DAG pipelines.",
            why_selected="Models complex multi-step data pipelines as explicit code-defined DAGs with operational visibility.",
            benefits=["Rich scheduling, retry, and backfill UI", "Huge operator ecosystem across warehouses and clouds"],
            limitations=["Not intended for sub-second streaming; heavy scheduler/metadata DB footprint"],
            trade_offs="Optimizes batch dependency visibility and operational recovery over real-time streaming.",
            alternatives=["Dagster", "Prefect", "Temporal", "Argo Workflows"],
            potential_improvements="Ensure DAG tasks are idempotent for safe backfills and push heavy compute out of the scheduler/workers.",
        ),
        TechnologyProfile(
            name="Dagster",
            category="Data Asset Orchestrator",
            general_problem="Asset-centric data pipeline orchestration, lineage tracking, and testable data engineering.",
            why_selected="Models pipelines around data assets rather than opaque tasks, improving lineage and local testability.",
            benefits=["First-class data asset lineage", "Strong local unit testing and type checks"],
            limitations=["Smaller legacy operator catalog than Airflow"],
            trade_offs="Prioritizes data-asset lineage and software-engineering rigor over Airflow's ubiquity.",
            alternatives=["Apache Airflow", "Prefect", "dbt Cloud"],
            potential_improvements="Attach freshness policies and asset checks to critical upstream datasets.",
        ),
        TechnologyProfile(
            name="Apache Spark",
            category="Distributed Data Processing",
            general_problem="Horizontally scalable batch and micro-batch processing over large datasets.",
            why_selected="Distributes transformations, joins, and aggregations across clusters when data exceeds single-node memory.",
            benefits=["Scales to terabytes across clusters", "Unified SQL, DataFrame, and MLlib APIs"],
            limitations=["JVM overhead and cluster tuning complexity (skew, shuffles, OOMs)"],
            trade_offs="Trades single-node simplicity and startup latency for horizontal distributed throughput.",
            alternatives=["Polars / DuckDB (single-node scale)", "Apache Flink (true streaming)", "dbt + cloud warehouse"],
            potential_improvements="Watch for partition skew, broadcast-join thresholds, and explicit schema enforcement on ingestion.",
        ),
        TechnologyProfile(
            name="dbt",
            category="Analytics Transformation Framework",
            general_problem="Modular, version-controlled, tested SQL transformations inside an analytical warehouse.",
            why_selected="Brings software engineering practices (DAG lineage, tests, docs, CI) to SQL data modeling.",
            benefits=["Automatic DAG dependency resolution via `ref()`", "Built-in data quality tests and lineage docs"],
            limitations=["SQL-centric; complex imperative ML/Python logic belongs outside or in separate compute"],
            trade_offs="Leverages warehouse compute and SQL readability at the cost of warehouse query spend.",
            alternatives=["Apache Spark", "SQLMesh", "Polars/Python ETL"],
            potential_improvements="Enforce `not_null`/`unique` schema tests and incremental materializations on large fact tables.",
        ),
        TechnologyProfile(
            name="PyTorch",
            category="Deep Learning / ML Framework",
            general_problem="Dynamic tensor computation, model architecture definition, and GPU-accelerated training/inference.",
            why_selected="Pythonic eager execution, research-to-production parity, and broad accelerator support.",
            benefits=["Intuitive dynamic computation graphs", "Massive pretrained model & ecosystem support"],
            limitations=["Serving latency and memory footprint require optimization (ONNX/TensorRT/batching) in production"],
            trade_offs="Prioritizes modeling flexibility and ecosystem depth over out-of-the-box serving infrastructure.",
            alternatives=["JAX", "TensorFlow", "scikit-learn / XGBoost (tabular ML)"],
            potential_improvements="Pin deterministic seeds, separate training from inference artifacts, and version model weights.",
        ),
        TechnologyProfile(
            name="scikit-learn",
            category="Classical Machine Learning",
            general_problem="Tabular feature preprocessing, model training, cross-validation, and evaluation pipelines.",
            why_selected="Consistent `fit`/`transform`/`predict` Pipeline API prevents training-serving skew.",
            benefits=["Simple, well-tested algorithms", "Composable `Pipeline` prevents data leakage"],
            limitations=["Single-machine CPU-oriented; not designed for deep learning or petabyte clusters"],
            trade_offs="Prioritizes interpretability, speed, and reliability over distributed deep learning.",
            alternatives=["XGBoost / LightGBM", "PyTorch", "Spark MLlib"],
            potential_improvements="Bundle preprocessing and estimators in serialized Pipelines and validate input feature schemas at inference.",
        ),
        TechnologyProfile(
            name="MLflow",
            category="ML Lifecycle & Model Registry",
            general_problem="Experiment tracking, parameter/metric logging, artifact storage, and model version promotion.",
            why_selected="Creates reproducibility and governance between offline training runs and production serving.",
            benefits=["Reproducible experiment lineage", "Centralized model registry stages"],
            limitations=["Requires managed artifact store and database backend for team scale"],
            trade_offs="Adds tracking instrumentation overhead to eliminate untraceable model artifacts.",
            alternatives=["Weights & Biases", "Vertex AI / SageMaker", "DVC"],
            potential_improvements="Log dataset hashes alongside hyperparameters so every production model is reproducible.",
        ),
        TechnologyProfile(
            name="Polars",
            category="High-Performance DataFrame Engine",
            general_problem="Fast multi-threaded columnar data manipulation and lazy query optimization.",
            why_selected="Rust-backed vectorized execution dramatically outperforms Pandas on large single-node datasets.",
            benefits=["Lazy query optimization & multi-core speed", "Low memory footprint via Apache Arrow"],
            limitations=["Smaller legacy third-party plugin ecosystem than Pandas"],
            trade_offs="Trades Pandas legacy familiarity for major speed and memory efficiency gains.",
            alternatives=["Pandas", "DuckDB", "Apache Spark"],
            potential_improvements="Prefer `scan_*` lazy frames over eager reads so predicate/projection pushdown stays active.",
        ),
        TechnologyProfile(
            name="Pandas",
            category="Data Manipulation Library",
            general_problem="Tabular data cleaning, exploration, and feature engineering in Python.",
            why_selected="Ubiquitous Python data API with deep integration across ML and scientific libraries.",
            benefits=["Universal Python data ecosystem compatibility", "Expressive tabular transformations"],
            limitations=["High memory overhead and mostly single-threaded execution on large datasets"],
            trade_offs="Optimizes developer velocity and compatibility over multi-core memory efficiency.",
            alternatives=["Polars", "DuckDB", "PySpark"],
            potential_improvements="Validate DataFrame schemas explicitly (e.g., Pandera) and avoid row-wise `.apply()` bottlenecks.",
        ),
        # Infrastructure, Gateway & AI Orchestration
        TechnologyProfile(
            name="Docker",
            category="Container Packaging & Orchestration",
            general_problem="Reproducible service packaging and multi-container runtime wiring.",
            why_selected="Eliminates environment drift between local development, CI, and production hosts.",
            benefits=["Consistent runtime environments", "Declarative multi-service wiring via Compose"],
            limitations=["Single-host Compose lacks cluster autoscaling and multi-node failover"],
            trade_offs="Balances local reproducibility against full cluster orchestration complexity.",
            alternatives=["Kubernetes", "Managed PaaS (Cloud Run, Fly.io, Render)"],
            potential_improvements="Confirm healthchecks, multi-stage builds, non-root users, and resource limits.",
        ),
        TechnologyProfile(
            name="Kubernetes",
            category="Container Orchestration",
            general_problem="Automated deployment, scaling, service discovery, and self-healing across clusters.",
            why_selected="Standardizes resilient multi-service operations across cloud or on-prem infrastructure.",
            benefits=["Self-healing rollouts & horizontal autoscaling", "Declarative service discovery and config management"],
            limitations=["High operational and cognitive complexity for small teams"],
            trade_offs="Accepts platform complexity in exchange for multi-node resilience and standardized operations.",
            alternatives=["Docker Compose (single host)", "Cloud Run / ECS", "Nomad"],
            potential_improvements="Verify liveness/readiness probes, PodDisruptionBudgets, and CPU/memory requests & limits.",
        ),
        TechnologyProfile(
            name="Terraform",
            category="Infrastructure as Code",
            general_problem="Declarative, version-controlled provisioning of cloud resources and networking.",
            why_selected="Prevents manual infrastructure drift and enables peer-reviewed environment changes.",
            benefits=["Reproducible multi-environment provisioning", "Explicit plan/diff before applying changes"],
            limitations=["State-file locking and drift management require disciplined workflows"],
            trade_offs="Trades ad-hoc console speed for repeatable, auditable infrastructure changes.",
            alternatives=["Pulumi", "AWS CDK / CloudFormation", "Crossplane"],
            potential_improvements="Store remote state with locking and isolate blast radius across environment modules.",
        ),
        TechnologyProfile(
            name="Nginx",
            category="Reverse Proxy / Edge Gateway",
            general_problem="Unified ingress routing, TLS termination, static serving, and upstream proxying.",
            why_selected="Provides a battle-tested single ingress boundary with low resource overhead.",
            benefits=["High-concurrency proxying & static serving", "Centralized headers, TLS, and timeout control"],
            limitations=["Static configs require reload; proxy timeouts can drop long-lived streams if mistuned"],
            trade_offs="Simple static edge proxy compared to dynamic service-mesh or cloud API gateways.",
            alternatives=["Caddy", "Traefik", "Envoy", "Cloud ALB"],
            potential_improvements="Verify upstream timeouts, rate limits, and WebSocket/SSE upgrade headers.",
        ),
        TechnologyProfile(
            name="LiteLLM",
            category="LLM Gateway",
            general_problem="Unified multi-provider LLM invocation across model vendors.",
            why_selected="Avoids single-vendor lock-in and standardizes streaming, retries, and cost accounting.",
            benefits=["Swap model providers cleanly", "Centralized token/cost tracking"],
            limitations=["Provider-specific quirks (JSON mode, reasoning tokens) still require defensive parsing"],
            trade_offs="Adds thin gateway abstraction in exchange for multi-provider flexibility.",
            alternatives=["Direct provider SDKs", "OpenRouter / Portkey"],
            potential_improvements="Instrument per-workflow latency and configure automatic fallback models.",
        ),
        TechnologyProfile(
            name="LangGraph",
            category="AI Workflow Orchestration",
            general_problem="Deterministic, stateful multi-step orchestration for AI pipelines.",
            why_selected="Models retrieval, synthesis, validation, and branching as inspectable state graphs.",
            benefits=["Predictable state transitions", "Clean separation of retrieval, generation, and verification nodes"],
            limitations=["Framework coupling compared to plain async Python functions"],
            trade_offs="Trades minimal custom code for structured stateful graph orchestration.",
            alternatives=["Plain async pipelines", "Temporal", "PydanticAI"],
            potential_improvements="Trace per-node latency and enforce bounded retries/timeouts on LLM nodes.",
        ),
    ]
    for b in builtins:
        register_technology_profile(b)


_seed_builtin_profiles()


def build_technology_profile(
    tech_name: str,
    used_files: list[str],
    docs_lower: str,
    role_hint: str | None = None,
) -> dict[str, Any]:
    """Return a 9-part technology intelligence record for known OR unknown technologies.

    Never drops unfamiliar technologies: when a technology isn't in the curated registry,
    synthesizes a clearly-labeled evidence-grounded profile from where it appears in the repo.
    """
    profile = _TECH_REGISTRY.get(tech_name.lower())
    is_documented = tech_name.lower() in docs_lower
    file_preview = ", ".join(f"`{f}`" for f in used_files[:3])

    if profile is not None:
        return {
            "technology": profile.name,
            "category": profile.category,
            "purpose_in_system": f"Observed across {file_preview} for {profile.general_problem.lower()}",
            "where_used": used_files[:6],
            "problem_solved": profile.general_problem,
            "rationale_status": "documented_and_verified" if is_documented else "technical_interpretation",
            "why_selected": (
                f"[Documented in repo docs + verified in code] {profile.why_selected}"
                if is_documented
                else f"[Reasonable technical interpretation — original decision not explicitly documented] {profile.why_selected}"
            ),
            "benefits": profile.benefits,
            "limitations": profile.limitations,
            "trade_offs": profile.trade_offs,
            "alternatives": profile.alternatives,
            "potential_improvements": profile.potential_improvements,
        }

    # Graceful fallback for unknown / niche / internal technologies!
    role_desc = role_hint or "specialized library or platform capability"
    return {
        "technology": tech_name,
        "category": "Detected Framework / Library",
        "purpose_in_system": f"Detected across {file_preview} providing {role_desc}.",
        "where_used": used_files[:6],
        "problem_solved": f"Provides {role_desc} referenced directly by this codebase.",
        "rationale_status": "documented_and_verified" if is_documented else "observed_only",
        "why_selected": (
            f"[Documented in repo docs + verified in code] `{tech_name}` is explicitly referenced in project documentation and manifests/imports."
            if is_documented
            else f"[Observed in repository manifests/imports — original selection rationale not documented] `{tech_name}` is actively integrated in {file_preview}."
        ),
        "benefits": [f"Directly supports {role_desc} without custom re-implementation"],
        "limitations": ["Consult the repository's internal docs or dependency pin versions to evaluate upgrade/maintenance constraints"],
        "trade_offs": "Reduces custom code at the cost of maintaining an external dependency contract.",
        "alternatives": ["Evaluate ecosystem peers only if performance, maintenance, or licensing constraints arise"],
        "potential_improvements": f"Ensure `{tech_name}` usage stays isolated behind clean internal boundaries and pinned versions.",
    }
