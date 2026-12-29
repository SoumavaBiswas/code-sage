"""Diverse 7-Archetype Generalization & Anti-Overfitting Validation Suite for CodeSage.

Validates that CodeSage adapts its architecture understanding, service map, workflows,
technology intelligence, design patterns, architecture review, and learning curriculum across:
  1. Simple Monolithic Application (Python Flask)
  2. Modular Monolith (Layered Python service with Repository Pattern)
  3. Microservices-Based Application (Polyglot Go/Node/Rust + gRPC + Compose + K8s)
  4. Event-Driven Distributed System (Kafka producers/consumers + Outbox)
  5. Frontend-Heavy Web Application (Next.js + React + TypeScript + Hooks + Store)
  6. Data Engineering & ML Platform (Airflow DAGs + dbt SQL + Polars + PyTorch + MLflow)
  7. Multi-Repository Organizational Ecosystem (6 repos + 55-repo scalability check)
  8. Pluggable extensibility & unknown-technology resilience + Anti-Overfitting Guard
"""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Lesson, Project, Repository, User, WorkspaceConfiguration
from app.services.analyzers.org_topology import build_organization_topology
from app.services.analyzers.tech_catalog import build_technology_profile
from app.services.indexing_service import index_project_sync

FORBIDDEN_OVERFIT_TERMS = (
    "resonance",
    "exotel",
    "whatsapp",
    "hotel",
    "conversationsession",
    "telephony",
)


def _init_git(repo_dir: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@codesage.dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "CodeSage Test"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial commit"], cwd=repo_dir, check=True)


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def _index_workspace_and_fetch(workspace_dir: Path, name: str) -> tuple[dict, list[dict]]:
    """Run the REAL end-to-end CodeSage indexing + Stage A + Stage B pipeline on a local workspace."""
    db = SessionLocal()
    user_id = None
    project_id = None
    try:
        uid = uuid.uuid4().hex[:8]
        user = User(
            email=f"matrix-{uid}@codesage.dev",
            username=f"matrix_{uid}",
            full_name="Matrix Tester",
            password_hash=hash_password("MatrixPass123!"),
        )
        db.add(user)
        db.flush()
        user_id = user.id

        project = Project(
            user_id=user.id,
            name=name,
            description=f"Matrix validation project: {name}",
            source_type="local_workspace",
            local_path=str(workspace_dir),
            status="pending",
        )
        db.add(project)
        db.flush()
        project_id = project.id

        db.add(WorkspaceConfiguration(project_id=project.id, root_path=str(workspace_dir), excluded_repos=[]))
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
            sys_model = (proj.architecture_summary or {}).get("system_model")
            assert sys_model is not None
            lessons = db.scalars(
                select(Lesson).where(Lesson.project_id == project_id).order_by(Lesson.order_index)
            ).all()
            lesson_dicts = [
                {
                    "level": l.level,
                    "chapter": l.chapter_title,
                    "title": l.title,
                    "objective": l.learning_objective,
                    "content_json": l.content_json,
                }
                for l in lessons
            ]
            # Anti-overfitting guard: ZERO Resonance AI terms anywhere in output!
            serialized = (json.dumps(sys_model) + json.dumps(lesson_dicts)).lower()
            for bad in FORBIDDEN_OVERFIT_TERMS:
                assert bad not in serialized, f"Overfitting leak detected: '{bad}' appeared in {name}!"
            return sys_model, lesson_dicts
        finally:
            db.close()
    finally:
        # Clean up test records from PostgreSQL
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


def test_archetype_1_simple_monolith(tmp_path: Path):
    repo = tmp_path / "bookmark-app"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# Bookmark App\n\nA simple Flask application for saving and tagging personal web bookmarks.",
            "requirements.txt": "flask==3.0.0\nsqlalchemy==2.0.0\n",
            "app.py": '''
from flask import Flask, request, jsonify
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

app = Flask(__name__)

class Base(DeclarativeBase):
    pass

class Bookmark(Base):
    __tablename__ = "bookmarks"
    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column()
    title: Mapped[str] = mapped_column()

@app.post("/bookmarks")
def create_bookmark():
    """Save a new bookmark."""
    bm = Bookmark(url="https://example.com", title="Example")
    return jsonify({"id": bm.id})

@app.get("/bookmarks")
def list_bookmarks():
    """List saved bookmarks."""
    return jsonify([])
''',
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "BookmarkMonolith")
    assert sys_model["system_archetype"]["archetype_id"] == "simple_monolith"
    techs = {t["technology"] for t in sys_model["technology_intelligence"]}
    assert "Flask" in techs
    assert any("bookmarks" in w["name"].lower() for w in sys_model["workflows"])
    assert len(lessons) >= 4
    # Must NOT hallucinate microservices or Kafka chapters
    all_titles = " ".join(l["title"].lower() for l in lessons)
    assert "kafka" not in all_titles
    assert "microservice" not in all_titles


def test_archetype_2_modular_monolith(tmp_path: Path):
    repo = tmp_path / "ledger-core"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# Ledger Core\n\nA modular accounting monolith with strict repository, service, and API layers.",
            "pyproject.toml": '[project]\ndependencies = ["fastapi", "sqlalchemy", "pydantic", "pytest"]\n',
            "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
            "app/models/ledger.py": '''
from sqlalchemy import ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column()

class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    amount_cents: Mapped[int] = mapped_column()
''',
            "app/repositories/ledger_repo.py": '''
from sqlalchemy import select
from app.models.ledger import Account, LedgerEntry

class LedgerRepository:
    def save_entry(self, db, account_id: int, amount: int):
        entry = LedgerEntry(account_id=account_id, amount_cents=amount)
        db.add(entry)
        return entry
''',
            "app/services/posting_service.py": '''
from app.repositories.ledger_repo import LedgerRepository

class PostingService:
    def post_transaction(self, db, account_id: int, amount: int):
        repo = LedgerRepository()
        return repo.save_entry(db, account_id, amount)
''',
            "app/api/routes.py": '''
from fastapi import APIRouter, Depends
from app.services.posting_service import PostingService

router = APIRouter()

@router.post("/entries")
def create_entry(db=Depends(lambda: None)):
    """Post an immutable ledger entry."""
    return PostingService().post_transaction(db, 1, 500)
''',
            "app/core/config.py": "DATABASE_URL = 'postgresql://localhost/ledger'\n",
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "LedgerModularMonolith")
    assert sys_model["system_archetype"]["archetype_id"] == "modular_monolith"
    patterns = {p["pattern"] for p in sys_model["design_patterns"]}
    assert "Repository Pattern" in patterns
    assert "Dependency Injection" in patterns
    assert sys_model["er_mermaid"] is not None
    assert "Account" in sys_model["er_mermaid"] and "LedgerEntry" in sys_model["er_mermaid"]


def test_archetype_3_microservices_polyglot(tmp_path: Path):
    repo = tmp_path / "commerce-mesh"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# Commerce Mesh\n\nPolyglot microservices platform across Go, Node.js, and Rust communicating over REST and gRPC.",
            "docker-compose.yml": """
services:
  auth-svc:
    build: ./services/auth-svc
    depends_on: [postgres]
  orders-svc:
    build: ./services/orders-svc
    depends_on: [postgres, auth-svc]
  inventory-svc:
    build: ./services/inventory-svc
    depends_on: [postgres]
  postgres:
    image: postgres:16
""",
            "proto/inventory.proto": """
syntax = "proto3";
service InventoryService {
  rpc ReserveStock (ReserveRequest) returns (ReserveResponse);
}
""",
            "k8s/orders-deploy.yaml": """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders-svc
spec:
  replicas: 3
""",
            "services/auth-svc/go.mod": "module auth-svc\nrequire github.com/gin-gonic/gin v1.9.0\n",
            "services/auth-svc/main.go": '''
package main
func main() {
    r.POST("/tokens", issueToken)
}
func issueToken() {}
''',
            "services/orders-svc/package.json": '{"dependencies": {"fastify": "^4.0.0", "@grpc/grpc-js": "^1.9.0"}}',
            "services/orders-svc/server.ts": '''
export function startOrders(fastify: any) {
  fastify.post("/orders", createOrder);
}
export function createOrder() { return true; }
''',
            "services/inventory-svc/Cargo.toml": '[dependencies]\naxum = "0.7"\ntokio = "1"\n',
            "services/inventory-svc/src/main.rs": '''
#[post("/reserve")]
async fn reserve_stock() {}
fn main() {}
''',
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "CommerceMicroservices")
    assert sys_model["system_archetype"]["archetype_id"] == "microservices_ecosystem"
    svc_names = {s["name"] for s in sys_model["service_map"]["services"]}
    assert {"auth-svc", "orders-svc", "inventory-svc", "postgres"}.issubset(svc_names)
    assert any("InventoryService.ReserveStock" in w["name"] or "orders" in w["name"].lower() for w in sys_model["workflows"])
    assert any("Service Boundaries" in l["title"] for l in lessons)


def test_archetype_4_event_driven_system(tmp_path: Path):
    repo = tmp_path / "stream-billing"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# Stream Billing\n\nEvent-driven billing engine using Apache Kafka for decoupled invoice and payment processing.",
            "pyproject.toml": '[project]\ndependencies = ["confluent-kafka", "sqlalchemy"]\n',
            "docker-compose.yml": """
services:
  kafka:
    image: confluentinc/cp-kafka:7.6.0
  billing-producer:
    build: .
    depends_on: [kafka]
  invoice-consumer:
    build: .
    depends_on: [kafka]
""",
            "events/producer.py": '''
import confluent_kafka

def publish_charge_event(producer, payload):
    """Publish charge requested event to Kafka."""
    producer.produce("billing.charges.requested", value=payload)
''',
            "events/consumer.py": '''
from confluent_kafka import KafkaConsumer

def start_invoice_worker():
    """Consume billing charge events and generate invoices."""
    consumer = KafkaConsumer("billing.charges.requested")
    for msg in consumer:
        handle_charge(msg)

def handle_charge(msg):
    return msg
''',
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "StreamBillingEvents")
    assert sys_model["system_archetype"]["archetype_id"] == "event_driven_system"
    patterns = {p["pattern"] for p in sys_model["design_patterns"]}
    assert "Event-Driven / Asynchronous Messaging" in patterns
    assert any(w["workflow_type"] == "event_async" for w in sys_model["workflows"])
    review_ids = {r["id"] for r in sys_model["architecture_review"]}
    assert "event-consumer-idempotency" in review_ids
    assert any("Broker" in l["title"] or "Event" in l["title"] for l in lessons)


def test_archetype_5_frontend_heavy_app(tmp_path: Path):
    repo = tmp_path / "analytics-dashboard-ui"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# Analytics Dashboard UI\n\nA Next.js and React TypeScript web application for interactive telemetry dashboards.",
            "package.json": json.dumps(
                {
                    "name": "analytics-dashboard-ui",
                    "dependencies": {
                        "next": "15.0.0",
                        "react": "19.0.0",
                        "@tanstack/react-query": "5.0.0",
                        "zustand": "5.0.0",
                        "tailwindcss": "3.4.0",
                    },
                }
            ),
            "src/app/dashboard/page.tsx": '''
import { useMetricsQuery } from "@/hooks/useMetricsQuery";
import { MetricsChart } from "@/components/MetricsChart";

export function DashboardPage() {
  const data = useMetricsQuery();
  return MetricsChart(data);
}
''',
            "src/hooks/useMetricsQuery.ts": '''
import { fetchMetrics } from "@/clients/metricsApi";

export function useMetricsQuery() {
  return fetchMetrics();
}
''',
            "src/clients/metricsApi.ts": '''
export async function fetchMetrics() {
  return fetch("/api/metrics");
}
''',
            "src/components/MetricsChart.tsx": '''
export function MetricsChart(props: { data: any }) {
  return props.data;
}
''',
            "src/store/filterStore.ts": '''
import { create } from "zustand";
export const useFilterStore = () => create(() => ({ range: "7d" }));
''',
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "AnalyticsFrontendApp")
    assert sys_model["system_archetype"]["archetype_id"] == "frontend_application"
    techs = {t["technology"] for t in sys_model["technology_intelligence"]}
    assert {"Next.js", "React", "TanStack Query", "Zustand"}.issubset(techs)
    assert any(w["workflow_type"] == "frontend_ui" for w in sys_model["workflows"])
    patterns = {p["pattern"] for p in sys_model["design_patterns"]}
    assert "Composable UI Hooks & Container Separation" in patterns
    review_ids = {r["id"] for r in sys_model["architecture_review"]}
    assert "fe-error-boundaries" in review_ids
    # MUST NOT falsely recommend DB transactions on a pure frontend SPA!
    assert "tx-boundaries" not in review_ids
    assert any("Frontend" in l["chapter"] or "Pages, Reusable Components" in l["title"] for l in lessons)


def test_archetype_6_data_ml_platform(tmp_path: Path):
    repo = tmp_path / "churn-ml-platform"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# Churn ML Platform\n\nBatch feature engineering, dbt transformations, and PyTorch churn model training orchestrated by Airflow.",
            "pyproject.toml": '[project]\ndependencies = ["apache-airflow", "polars", "torch", "mlflow", "dbt-core"]\n',
            "dbt_project.yml": "name: churn_analytics\nversion: 1.0.0\n",
            "dags/churn_dag.py": '''
from airflow.decorators import dag
from features.build_features import build_customer_features
from training.train_model import train_churn_model

@dag(schedule="@daily")
def daily_churn_pipeline():
    """Orchestrate daily feature computation and churn model training."""
    feats = build_customer_features()
    train_churn_model(feats)
''',
            "models/fct_customer_activity.sql": '''
SELECT customer_id, count(*) AS events_30d
FROM {{ ref('stg_events') }}
GROUP BY 1
''',
            "features/build_features.py": '''
import polars as pl

def build_customer_features():
    """Compute vectorized customer churn features with Polars."""
    return pl.DataFrame({"customer_id": [1], "score": [0.5]})
''',
            "training/train_model.py": '''
import torch
import torch.nn as nn
import mlflow

class ChurnNet(nn.Module):
    def forward(self, x):
        return x

def train_churn_model(features):
    """Train PyTorch churn model and log metrics to MLflow."""
    model = ChurnNet()
    mlflow.log_metric("auc", 0.89)
    return model
''',
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "ChurnMLPlatform")
    assert sys_model["system_archetype"]["archetype_id"] == "data_ml_platform"
    techs = {t["technology"] for t in sys_model["technology_intelligence"]}
    assert {"Apache Airflow", "dbt", "Polars", "PyTorch", "MLflow"}.issubset(techs)
    assert any(w["workflow_type"] == "data_pipeline" for w in sys_model["workflows"])
    patterns = {p["pattern"] for p in sys_model["design_patterns"]}
    assert "Pipeline / DAG Processing Architecture" in patterns
    review_ids = {r["id"] for r in sys_model["architecture_review"]}
    assert "data-idempotent-backfills" in review_ids
    # MUST NOT falsely recommend API rate limiting on a batch ML platform with zero HTTP endpoints!
    assert "api-rate-limiting" not in review_ids
    assert any("Data" in l["chapter"] or "Pipeline" in l["title"] for l in lessons)


def test_archetype_7_multi_repo_org_and_scalability(tmp_path: Path):
    org_ws = tmp_path / "acme-engineering-org"
    org_ws.mkdir()

    repos_spec = {
        "shared-contracts": {
            "pyproject.toml": '[project]\nname = "shared-contracts"\ndependencies = ["pydantic"]\n',
            "shared_contracts/events.py": "from pydantic import BaseModel\nclass OrderPlaced(BaseModel):\n    order_id: str\n",
        },
        "identity-service": {
            "pyproject.toml": '[project]\ndependencies = ["fastapi"]\n',
            "app.py": 'import shared_contracts\nfrom fastapi import FastAPI\napp = FastAPI()\n@app.post("/auth/verify")\ndef verify_token(): return True\n',
        },
        "catalog-service": {
            "pyproject.toml": '[project]\ndependencies = ["fastapi"]\n',
            "app.py": 'import shared_contracts\nfrom fastapi import FastAPI\napp = FastAPI()\n@app.get("/items")\ndef list_items(): return []\n',
        },
        "checkout-service": {
            "pyproject.toml": '[project]\ndependencies = ["fastapi", "httpx"]\n',
            "app.py": 'import shared_contracts\nfrom fastapi import FastAPI\napp = FastAPI()\nCATALOG_URL = "http://catalog-service:8000/items"\n@app.post("/checkout")\ndef run_checkout(): return {"ok": True}\n',
        },
        "analytics-etl": {
            "pyproject.toml": '[project]\ndependencies = ["polars", "apache-airflow"]\n',
            "dags/sync.py": 'import shared_contracts\nimport polars as pl\nfrom airflow.decorators import dag\n@dag\ndef sync_orders(): pass\n',
        },
        "storefront-web": {
            "package.json": '{"dependencies": {"react": "19.0.0", "next": "15.0.0"}}',
            "src/app/page.tsx": 'export function StorefrontPage() { return fetch("http://checkout-service:8080/checkout"); }\n',
        },
    }

    for rname, files in repos_spec.items():
        rdir = org_ws / rname
        rdir.mkdir()
        _write_files(rdir, files)
        _init_git(rdir)

    sys_model, lessons = _index_workspace_and_fetch(org_ws, "AcmeOrgEcosystem")
    assert sys_model["system_archetype"]["archetype_id"] == "multi_repo_ecosystem"
    org_topo = sys_model["organization_topology"]
    assert org_topo["is_multi_repo"] is True
    assert org_topo["repository_count"] == 6
    assert len(org_topo["tiers"]) >= 3
    shared_names = {s["name"] for s in org_topo["shared_libraries"]}
    assert "shared-contracts" in shared_names
    review_ids = {r["id"] for r in sys_model["architecture_review"]}
    assert "org-shared-lib-governance" in review_ids
    assert any("Service Boundaries" in l["title"] for l in lessons)

    # Scalability stress test: 55-repository organization produces clean tier-clustered diagram!
    synthetic_repos = [
        SimpleNamespace(
            id=f"r-{i}",
            name=f"shared-lib-{i}" if i < 5 else (f"web-app-{i}" if i < 12 else (f"data-pipe-{i}" if i < 20 else f"domain-svc-{i}")),
            primary_language="python" if i % 2 == 0 else "typescript",
            frameworks=["React"] if 5 <= i < 12 else (["Apache Airflow"] if 12 <= i < 20 else ["FastAPI"]),
            file_count=40,
        )
        for i in range(55)
    ]
    synthetic_rels = [
        SimpleNamespace(
            source_name=f"domain-svc-{i}",
            target_name=f"shared-lib-{i % 5}",
            relationship_type="repo_depends_on",
            is_inferred=False,
            evidence_snippet="package import",
        )
        for i in range(20, 55)
    ]
    large_topo = build_organization_topology(synthetic_repos, [], synthetic_rels)
    assert large_topo["repository_count"] == 55
    assert large_topo["clustered_mermaid"] is not None
    # Clustered Mermaid stays concise (tier nodes, NOT 55 cluttered boxes!)
    assert "(35 repos)" in large_topo["clustered_mermaid"]
    assert len(large_topo["clustered_mermaid"].splitlines()) <= 20


def test_unknown_technology_graceful_synthesis():
    """Unknown/proprietary libraries must NEVER crash or be dropped—they get grounded profiles."""
    undoc_profile = build_technology_profile(
        tech_name="AcmeProprietaryBus",
        used_files=["services/dispatch/bus.py", "pyproject.toml"],
        docs_lower="general project overview",
        role_hint="internal event transport",
    )
    assert undoc_profile["technology"] == "AcmeProprietaryBus"
    assert undoc_profile["rationale_status"] == "observed_only"
    assert "services/dispatch/bus.py" in undoc_profile["where_used"]
    assert undoc_profile["problem_solved"]

    doc_profile = build_technology_profile(
        tech_name="AcmeProprietaryBus",
        used_files=["services/dispatch/bus.py"],
        docs_lower="we use acmeproprietarybus for reliable internal event transport",
        role_hint="internal event transport",
    )
    assert doc_profile["rationale_status"] == "documented_and_verified"


def test_archetype_8_cli_developer_tool(tmp_path: Path):
    repo = tmp_path / "schemadiff-cli"
    repo.mkdir()
    _write_files(
        repo,
        {
            "README.md": "# SchemaDiff CLI\n\nA developer command-line tool for comparing SQL schemas and generating safe migration plans.",
            "pyproject.toml": '[project]\ndependencies = ["typer", "pytest"]\n',
            "cli/main.py": '''
import typer
from core.differ import compute_diff

app = typer.Typer()

@app.command()
def diff(source: str, target: str):
    """Compare two SQL schema files and print a migration plan."""
    return compute_diff(source, target)
''',
            "core/differ.py": '''
def compute_diff(source: str, target: str) -> list[str]:
    """Compute minimal additive schema migration statements."""
    return [f"-- diff {source} -> {target}"]
''',
        },
    )
    _init_git(repo)

    sys_model, lessons = _index_workspace_and_fetch(repo, "SchemaDiffCLI")
    assert sys_model["system_archetype"]["archetype_id"] == "library_or_cli"
    assert any(w["workflow_type"] == "cli_command" for w in sys_model["workflows"])
    assert any("Public Interface" in l["title"] for l in lessons)
    review_ids = {r["id"] for r in sys_model["architecture_review"]}
    assert "tx-boundaries" not in review_ids
    assert "api-rate-limiting" not in review_ids
