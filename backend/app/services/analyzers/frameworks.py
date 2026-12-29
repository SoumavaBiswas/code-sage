"""Pluggable Framework & Technology Detectors across ecosystems.

Supports Python (Web, Data Engineering, ML/AI, CLI), JavaScript/TypeScript (Frontend & Backend),
Go, Rust, Java/JVM, C#/.NET, PHP, Infrastructure-as-Code (Docker, Kubernetes, Terraform, Helm),
and Data/API Contracts (dbt, GraphQL, gRPC/Protobuf).

New detectors can be registered at runtime via `register_framework_detector(...)` without modifying core logic.
Unknown packages/technologies never break detection—they are preserved gracefully.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable

FrameworkDetector = Callable[[Path], set[str]]

_FRAMEWORK_DETECTORS: list[FrameworkDetector] = []


def register_framework_detector(detector: FrameworkDetector) -> FrameworkDetector:
    """Register a pluggable repository framework detector."""
    if detector not in _FRAMEWORK_DETECTORS:
        _FRAMEWORK_DETECTORS.append(detector)
    return detector


def _read_text_safe(path: Path, max_bytes: int = 200_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:max_bytes]
    except OSError:
        return ""


@register_framework_detector
def detect_js_ts_ecosystem(repo_dir: Path) -> set[str]:
    found: set[str] = set()
    # Check root and common monorepo package.json locations (bounded depth)
    pkg_candidates = [repo_dir / "package.json"]
    for sub in ("frontend", "web", "client", "app", "ui", "server", "api", "backend"):
        p = repo_dir / sub / "package.json"
        if p.is_file():
            pkg_candidates.append(p)
    for ws_dir in ("apps", "packages", "services"):
        wd = repo_dir / ws_dir
        if wd.is_dir():
            for child in sorted(wd.iterdir())[:12]:
                p = child / "package.json"
                if p.is_file():
                    pkg_candidates.append(p)

    dep_map = {
        "next": "Next.js",
        "react": "React",
        "vue": "Vue.js",
        "nuxt": "Nuxt",
        "svelte": "Svelte",
        "@sveltejs/kit": "SvelteKit",
        "@angular/core": "Angular",
        "vite": "Vite",
        "astro": "Astro",
        "remix": "Remix",
        "@tanstack/react-query": "TanStack Query",
        "redux": "Redux",
        "@reduxjs/toolkit": "Redux Toolkit",
        "zustand": "Zustand",
        "tailwindcss": "Tailwind CSS",
        "express": "Express.js",
        "fastify": "Fastify",
        "@nestjs/core": "NestJS",
        "koa": "Koa",
        "hono": "Hono",
        "prisma": "Prisma",
        "@prisma/client": "Prisma",
        "typeorm": "TypeORM",
        "drizzle-orm": "Drizzle ORM",
        "mongoose": "Mongoose",
        "graphql": "GraphQL",
        "@apollo/server": "Apollo GraphQL",
        "@trpc/server": "tRPC",
        "@grpc/grpc-js": "gRPC",
        "bullmq": "BullMQ",
        "kafkajs": "Apache Kafka",
        "amqplib": "RabbitMQ",
        "nats": "NATS",
        "redis": "Redis",
        "ioredis": "Redis",
        "playwright": "Playwright",
        "vitest": "Vitest",
        "jest": "Jest",
    }

    for pkg_json in pkg_candidates:
        if not pkg_json.is_file():
            continue
        try:
            data = json.loads(_read_text_safe(pkg_json))
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            for k, label in dep_map.items():
                if k in deps:
                    found.add(label)
        except Exception:
            continue
    return found


@register_framework_detector
def detect_python_ecosystem(repo_dir: Path) -> set[str]:
    found: set[str] = set()
    candidates: list[Path] = []
    for base in [repo_dir] + [repo_dir / s for s in ("backend", "server", "api", "service", "pipelines", "ml", "worker") if (repo_dir / s).is_dir()]:
        for name in ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "Pipfile", "setup.py", "setup.cfg"):
            p = base / name
            if p.is_file():
                candidates.append(p)

    py_map = {
        "fastapi": "FastAPI",
        "django": "Django",
        "flask": "Flask",
        "litestar": "Litestar",
        "starlette": "Starlette",
        "tornado": "Tornado",
        "sqlalchemy": "SQLAlchemy ORM",
        "alembic": "Alembic",
        "sqlmodel": "SQLModel",
        "pydantic": "Pydantic",
        "celery": "Celery",
        "dramatiq": "Dramatiq",
        "temporalio": "Temporal",
        "langgraph": "LangGraph",
        "langchain": "LangChain",
        "litellm": "LiteLLM",
        "pgvector": "pgvector",
        "redis": "Redis",
        "confluent-kafka": "Apache Kafka",
        "kafka-python": "Apache Kafka",
        "aiokafka": "Apache Kafka",
        "pika": "RabbitMQ",
        "kombu": "RabbitMQ",
        "nats-py": "NATS",
        "grpcio": "gRPC",
        "strawberry-graphql": "GraphQL",
        "graphene": "GraphQL",
        # Data Engineering & ML/AI platforms
        "apache-airflow": "Apache Airflow",
        "airflow": "Apache Airflow",
        "dagster": "Dagster",
        "prefect": "Prefect",
        "pyspark": "Apache Spark",
        "dbt-core": "dbt",
        "polars": "Polars",
        "pandas": "Pandas",
        "duckdb": "DuckDB",
        "torch": "PyTorch",
        "tensorflow": "TensorFlow",
        "scikit-learn": "scikit-learn",
        "xgboost": "XGBoost",
        "lightgbm": "LightGBM",
        "mlflow": "MLflow",
        "ray": "Ray",
        "transformers": "Hugging Face Transformers",
        "feast": "Feast Feature Store",
        "great-expectations": "Great Expectations",
        # CLI & Dev Tools
        "typer": "Typer CLI",
        "click": "Click CLI",
        "pytest": "pytest",
    }

    for p in candidates:
        text = _read_text_safe(p).lower()
        for k, label in py_map.items():
            if re.search(rf"(?<![a-z0-9_-]){re.escape(k)}(?![a-z0-9_-])", text):
                found.add(label)
    return found


@register_framework_detector
def detect_go_ecosystem(repo_dir: Path) -> set[str]:
    found: set[str] = set()
    go_mod = repo_dir / "go.mod"
    if not go_mod.is_file():
        return found
    text = _read_text_safe(go_mod).lower()
    go_map = {
        "gin-gonic/gin": "Go Gin",
        "gofiber/fiber": "Go Fiber",
        "labstack/echo": "Go Echo",
        "go-chi/chi": "Go Chi",
        "gorilla/mux": "Gorilla Mux",
        "gorm.io/gorm": "GORM",
        "sqlx": "SQLx",
        "google.golang.org/grpc": "gRPC",
        "segmentio/kafka-go": "Apache Kafka",
        "ibm/sarama": "Apache Kafka",
        "confluent-kafka-go": "Apache Kafka",
        "nats-io/nats.go": "NATS",
        "rabbitmq/amqp091-go": "RabbitMQ",
        "redis/go-redis": "Redis",
        "spf13/cobra": "Cobra CLI",
        "go.temporal.io": "Temporal",
        "opentelemetry.io": "OpenTelemetry",
    }
    for k, label in go_map.items():
        if k in text:
            found.add(label)
    return found


@register_framework_detector
def detect_rust_ecosystem(repo_dir: Path) -> set[str]:
    found: set[str] = set()
    cargo = repo_dir / "Cargo.toml"
    if not cargo.is_file():
        return found
    text = _read_text_safe(cargo).lower()
    rust_map = {
        "axum": "Axum",
        "actix-web": "Actix Web",
        "rocket": "Rocket",
        "tokio": "Tokio",
        "tonic": "gRPC",
        "sqlx": "SQLx",
        "diesel": "Diesel ORM",
        "sea-orm": "SeaORM",
        "serde": "Serde",
        "clap": "Clap CLI",
        "rdkafka": "Apache Kafka",
        "lapin": "RabbitMQ",
        "async-nats": "NATS",
        "redis": "Redis",
        "polars": "Polars",
    }
    for k, label in rust_map.items():
        if re.search(rf"(?<![a-z0-9_-]){re.escape(k)}(?![a-z0-9_-])", text):
            found.add(label)
    return found


@register_framework_detector
def detect_jvm_dotnet_php_ecosystems(repo_dir: Path) -> set[str]:
    found: set[str] = set()
    for jf in (repo_dir / "pom.xml", repo_dir / "build.gradle", repo_dir / "build.gradle.kts"):
        if jf.is_file():
            text = _read_text_safe(jf).lower()
            for k, label in [
                ("spring-boot", "Spring Boot"),
                ("quarkus", "Quarkus"),
                ("micronaut", "Micronaut"),
                ("hibernate", "Hibernate"),
                ("kafka", "Apache Kafka"),
                ("rabbitmq", "RabbitMQ"),
                ("grpc", "gRPC"),
                ("spark-core", "Apache Spark"),
                ("flink", "Apache Flink"),
            ]:
                if k in text:
                    found.add(label)

    for csproj in list(repo_dir.glob("*.csproj"))[:5] + list(repo_dir.glob("*/*.csproj"))[:5]:
        text = _read_text_safe(csproj).lower()
        if "microsoft.aspnetcore" in text or "sdk=\"microsoft.net.sdk.web\"" in text:
            found.add("ASP.NET Core")
        if "entityframeworkcore" in text:
            found.add("Entity Framework Core")
        if "masstransit" in text:
            found.add("MassTransit")
        if "confluent.kafka" in text:
            found.add("Apache Kafka")

    composer = repo_dir / "composer.json"
    if composer.is_file():
        text = _read_text_safe(composer).lower()
        if "laravel" in text:
            found.add("Laravel")
        if "symfony" in text:
            found.add("Symfony")
    return found


@register_framework_detector
def detect_data_and_infra_ecosystems(repo_dir: Path) -> set[str]:
    found: set[str] = set()
    if (repo_dir / "dbt_project.yml").is_file():
        found.add("dbt")
    if (repo_dir / "Dockerfile").is_file() or list(repo_dir.glob("docker-compose*.y*ml")):
        found.add("Docker")
    if any((repo_dir / d).is_dir() for d in ("k8s", "kubernetes", "helm")) or (repo_dir / "Chart.yaml").is_file():
        found.add("Kubernetes")
    if list(repo_dir.glob("*.tf")) or (repo_dir / "terraform").is_dir():
        found.add("Terraform")
    if list(repo_dir.glob("*.proto")) or (repo_dir / "proto").is_dir():
        found.add("gRPC")
    if list(repo_dir.glob("*.graphql")) or (repo_dir / "schema.graphql").is_file():
        found.add("GraphQL")
    return found


def detect_project_frameworks(repo_dir: Path) -> list[str]:
    """Execute all registered framework detectors safely (read-only, fault-tolerant)."""
    detected: set[str] = set()
    for detector in _FRAMEWORK_DETECTORS:
        try:
            detected.update(detector(repo_dir))
        except Exception:
            continue
    return sorted(detected)
