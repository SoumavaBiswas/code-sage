"""Autonomous Web-Researched Domain Intelligence Validation Suite.

Validates EVERY requirement of autonomous web research & persistent Domain Knowledge Base:
1. Source Authority Ranking (Regulator/Gov -> Industry Assoc -> Standards Body -> Docs -> Reference -> Web)
   & SSRF URL guard (blocks private/loopback/metadata IPs).
2. Live Autonomous Web Research across 6 diverse industries (zero hardcoded definitions!):
   - Real Estate (including an LLM-using real estate app — proves `Agent` is researched as a
     REAL ESTATE AGENT, NOT confused with an AI agent!)
   - Banking & Financial Services (`Debt`, `Repayment`, `Ledger`)
   - Insurance (`Policy`, `Claim`, `Underwriting`)
   - Healthcare (`Patient`, `Encounter`, `Claim`, `Provider`)
   - Logistics & Supply Chain (`Shipment`, `Carrier`, `Waybill`)
   - E-Commerce & Retail (`SKU`, `Order`, `Fulfillment`)
3. Strict 3-Layer Knowledge Separation (`industry_knowledge` with external source URLs & timestamps,
   `project_knowledge` with implemented vs unimplemented boundaries, `engineering_interpretation`).
4. Persistent PostgreSQL Domain Knowledge Base (`domain_knowledge_entries` & `project_domain_concepts`)
   & Caching Efficiency: a second project in the same industry reuses cached entries with 0 live searches!
5. Honest Uncertainty Handling: an ambiguous minimal repo with bare `Agent` communicates uncertainty
   instead of fabricating industry facts.
"""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    DomainKnowledgeEntry,
    GlossaryEntry,
    Lesson,
    Project,
    ProjectDomainConcept,
    User,
    WorkspaceConfiguration,
)
from app.services.indexing_service import index_project_sync
from app.services.web_research_client import classify_source_authority, is_safe_public_url
from app.services.workflows.teaching_workflow import run_teaching_workflow


def _init_git(repo_dir: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "research@codesage.dev"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "CodeSage Research Test"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial commit"], cwd=repo_dir, check=True)


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def _run_domain_pipeline(repo_dir: Path, name: str, tutor_query: str | None = None):
    db = SessionLocal()
    user_id = None
    project_id = None
    try:
        uid = uuid.uuid4().hex[:8]
        user = User(
            email=f"res-{uid}@codesage.dev",
            username=f"res_{uid}",
            full_name="Research Tester",
            password_hash=hash_password("ResearchPass123!"),
        )
        db.add(user)
        db.flush()
        user_id = user.id

        project = Project(
            user_id=user.id,
            name=name,
            description=f"Domain research test project: {name}",
            source_type="local_workspace",
            local_path=str(repo_dir),
            status="pending",
        )
        db.add(project)
        db.flush()
        project_id = project.id
        db.add(WorkspaceConfiguration(project_id=project.id, root_path=str(repo_dir), excluded_repos=[]))
        db.commit()
    finally:
        db.close()

    try:
        res = index_project_sync(project_id, incremental=False)
        assert res["status"] == "ready"

        db = SessionLocal()
        try:
            proj = db.get(Project, project_id)
            usr = db.get(User, user_id)
            assert proj is not None and usr is not None
            sys_model = (proj.architecture_summary or {}).get("system_model") or {}
            dom_intel = sys_model.get("domain_intelligence") or {}
            proj_domain_rows = db.scalars(
                select(ProjectDomainConcept).where(ProjectDomainConcept.project_id == project_id)
            ).all()
            lessons = db.scalars(select(Lesson).where(Lesson.project_id == project_id).order_by(Lesson.order_index)).all()

            tutor_reply = None
            if tutor_query:
                out = run_teaching_workflow(
                    db=db,
                    user=usr,
                    project=proj,
                    lesson_id=lessons[0].id if lessons else None,
                    conversation_id=None,
                    user_message=tutor_query,
                    action_type="explain_domain",
                    difficulty_mode="beginner",
                )
                tutor_reply = out["message"].content

            return (
                dom_intel,
                len(proj_domain_rows),
                [{"level": l.level, "title": l.title, "kt_steps": (l.content_json or {}).get("kt_steps", [])} for l in lessons],
                tutor_reply,
            )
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


def test_source_authority_ranking_and_ssrf_guard():
    t1, _, r1 = classify_source_authority("https://www.consumerfinance.gov/ask-cfpb/test")
    t2, _, r2 = classify_source_authority("https://www.nar.realtor/about-nar")
    t3, _, r3 = classify_source_authority("https://www.hl7.org/fhir/patient.html")
    t4, _, r4 = classify_source_authority("https://docs.stripe.com/api/charges")
    t5, _, r5 = classify_source_authority("https://en.wikipedia.org/wiki/Real_estate_agent")
    t6, _, r6 = classify_source_authority("https://random-blog-example.xyz/post")

    assert (t1, r1) == ("regulatory_government", 1)
    assert (t2, r2) == ("industry_association", 2)
    assert (t3, r3) == ("standards_body", 3)
    assert (t4, r4) == ("official_documentation", 4)
    assert (t5, r5) == ("reputable_reference", 5)
    assert (t6, r6) == ("general_web", 6)
    assert r1 < r2 < r3 < r4 < r5 < r6

    # SSRF guard blocks loopback, private IPs, and non-HTTP schemes
    assert is_safe_public_url("http://127.0.0.1:8400/health") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("file:///etc/passwd") is False


def test_real_estate_live_web_research_and_cache_reuse(tmp_path: Path):
    """Real estate app that ALSO uses LLMs internally: Agent MUST be researched as a Real Estate Agent!"""
    repo1 = tmp_path / "estate-alpha"
    repo1.mkdir()
    _write_files(
        repo1,
        {
            "README.md": "# Estate Alpha\n\nReal estate brokerage, MLS property listing, valuation, and escrow platform using internal LLM summaries.",
            "pyproject.toml": '[project]\ndependencies = ["fastapi", "sqlalchemy", "openai"]\n',
            "app/models/estate.py": '''
from sqlalchemy import ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase): pass

class Broker(Base):
    __tablename__ = "brokers"
    id: Mapped[int] = mapped_column(primary_key=True)
    license_id: Mapped[str] = mapped_column()

class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[int] = mapped_column(primary_key=True)
    broker_id: Mapped[int] = mapped_column(ForeignKey("brokers.id"))

class Property(Base):
    __tablename__ = "properties"
    id: Mapped[int] = mapped_column(primary_key=True)
    parcel_address: Mapped[str] = mapped_column()

class Listing(Base):
    __tablename__ = "listings"
    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    asking_price: Mapped[int] = mapped_column()

class Escrow(Base):
    __tablename__ = "escrows"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"))
''',
            "app/api/listings.py": '''
from fastapi import APIRouter
from app.models.estate import Listing

router = APIRouter()

@router.post("/listings")
def create_listing(db=None):
    """Publish a real estate listing."""
    l = Listing(property_id=1, agent_id=1, asking_price=450000)
    if db:
        db.add(l)
    return l
''',
        },
    )
    _init_git(repo1)

    dom1, row_count1, lessons1, tutor_reply = _run_domain_pipeline(
        repo1, "EstateAlpha", tutor_query="What is an Agent in this real estate project?"
    )
    assert dom1["industry"]["primary_domain_id"] == "real_estate"
    assert row_count1 >= 4
    assert dom1["research_metadata"]["total_sources_cited"] >= 1
    assert len(dom1["industry_workflows"]) >= 1

    by_term = {c["term"].lower(): c for c in dom1["concepts"]}
    assert "agent" in by_term and "listing" in by_term and "escrow" in by_term

    agent_c = by_term["agent"]
    # Strict 3-layer separation verified!
    assert "industry_knowledge" in agent_c and "project_knowledge" in agent_c and "engineering_interpretation" in agent_c
    # Real-world external web research found real estate meaning (NOT AI agent!)
    rw = agent_c["industry_knowledge"]["real_world_definition"].lower()
    assert any(k in rw for k in ("real estate", "property", "broker", "buyer", "seller"))
    assert len(agent_c["industry_knowledge"]["sources"]) >= 1
    assert agent_c["industry_knowledge"]["sources"][0]["url"].startswith("http")
    assert agent_c["industry_knowledge"]["retrieved_at"] is not None

    # Verify explain_domain tutor response cites Layer 1 + Layer 2 + Source URL!
    assert tutor_reply and "Layer 1" in tutor_reply and "Layer 2" in tutor_reply and "http" in tutor_reply

    # SECOND real estate project MUST reuse persistent PostgreSQL DomainKnowledgeEntry cache (0 redundant web searches!)
    repo2 = tmp_path / "estate-beta"
    repo2.mkdir()
    _write_files(
        repo2,
        {
            "README.md": "# Estate Beta\n\nReal estate MLS brokerage and property listing system.",
            "models.py": '''
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
class Base(DeclarativeBase): pass
class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[int] = mapped_column(primary_key=True)
class Listing(Base):
    __tablename__ = "listings"
    id: Mapped[int] = mapped_column(primary_key=True)
class Escrow(Base):
    __tablename__ = "escrows"
    id: Mapped[int] = mapped_column(primary_key=True)
''',
        },
    )
    _init_git(repo2)
    dom2, _, _, _ = _run_domain_pipeline(repo2, "EstateBeta")
    assert dom2["industry"]["primary_domain_id"] == "real_estate"
    assert dom2["research_metadata"]["cache_hits"] >= 3
    assert dom2["research_metadata"]["live_web_searches"] == 0


def test_multi_industry_autonomous_web_research_and_ambiguity(tmp_path: Path):
    """Test Banking/Finance, Insurance, Healthcare, Logistics, E-Commerce, and Ambiguous repos."""
    cases = [
        (
            "credit-core",
            "finance",
            "# CreditCore\n\nCommercial debt origination, loan principal, interest amortization, repayment schedules, and ledger accounting.",
            "class Debt(Base):\n    __tablename__='debts'\n    id: Mapped[int]=mapped_column(primary_key=True)\nclass Ledger(Base):\n    __tablename__='ledgers'\n    id: Mapped[int]=mapped_column(primary_key=True)\n",
            "debt",
            ("borrow", "lend", "repay", "money", "obligation", "credit", "interest"),
        ),
        (
            "shield-insure",
            "insurance",
            "# ShieldInsure\n\nInsurance underwriting, policyholder policy binding, deductible and premium calculation, and claims adjudication.",
            "class Policy(Base):\n    __tablename__='policies'\n    id: Mapped[int]=mapped_column(primary_key=True)\nclass Claim(Base):\n    __tablename__='claims'\n    id: Mapped[int]=mapped_column(primary_key=True)\n",
            "policy",
            ("insur", "policy", "contract", "coverage", "risk", "premium"),
        ),
        (
            "medchart-ehr",
            "healthcare",
            "# MedChart EHR\n\nClinical patient record, FHIR encounter, physician diagnosis, and healthcare billing claim system.",
            "class Patient(Base):\n    __tablename__='patients'\n    id: Mapped[int]=mapped_column(primary_key=True)\nclass Diagnosis(Base):\n    __tablename__='diagnoses'\n    id: Mapped[int]=mapped_column(primary_key=True)\n",
            "patient",
            ("medic", "health", "care", "clinic", "hospital", "treatment", "patient"),
        ),
        (
            "freight-hub",
            "logistics",
            "# FreightHub\n\nGlobal logistics and supply chain shipment tracking, freight carrier dispatch, warehouse manifests, and customs waybills.",
            "class Shipment(Base):\n    __tablename__='shipments'\n    id: Mapped[int]=mapped_column(primary_key=True)\nclass Waybill(Base):\n    __tablename__='waybills'\n    id: Mapped[int]=mapped_column(primary_key=True)\n",
            "waybill",
            ("carrier", "goods", "cargo", "transport", "ship", "freight", "waybill"),
        ),
        (
            "shop-core",
            "ecommerce",
            "# ShopCore\n\nE-commerce storefront, SKU catalog, shopping cart, checkout order, and warehouse fulfillment.",
            "class Order(Base):\n    __tablename__='orders'\n    id: Mapped[int]=mapped_column(primary_key=True)\nclass Inventory(Base):\n    __tablename__='inventories'\n    id: Mapped[int]=mapped_column(primary_key=True)\n",
            "inventory",
            ("goods", "stock", "product", "sale", "retail", "supply", "inventory"),
        ),
    ]

    for slug, expected_ind, readme, models_body, check_term, expected_words in cases:
        rdir = tmp_path / slug
        rdir.mkdir()
        _write_files(
            rdir,
            {
                "README.md": readme,
                "models.py": "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\nclass Base(DeclarativeBase): pass\n" + models_body,
            },
        )
        _init_git(rdir)
        dom, row_cnt, _, _ = _run_domain_pipeline(rdir, slug)
        assert dom["industry"]["primary_domain_id"] == expected_ind, f"{slug} got {dom['industry']}"
        assert row_cnt >= 2
        by_t = {c["term"].lower(): c for c in dom["concepts"]}
        assert check_term in by_t
        rw = by_t[check_term]["industry_knowledge"]["real_world_definition"].lower()
        assert any(w in rw for w in expected_words), f"{slug}/{check_term} unexpected web def: {rw[:200]}"
        assert len(by_t[check_term]["industry_knowledge"]["sources"]) >= 1

    # Ambiguous bare repo MUST communicate uncertainty instead of fabricating an industry!
    amb = tmp_path / "opaque-tool"
    amb.mkdir()
    _write_files(amb, {"core.py": "class Agent:\n    def run(self, x):\n        return x\n"})
    _init_git(amb)
    amb_dom, _, _, _ = _run_domain_pipeline(amb, "OpaqueTool")
    assert amb_dom["industry"]["confidence"] == "ambiguous"
    assert amb_dom["research_metadata"]["live_web_searches"] == 0
    amb_terms = {c["term"].lower(): c for c in amb_dom["concepts"]}
    assert amb_terms["agent"]["ambiguity_note"] and "ambiguous" in amb_terms["agent"]["ambiguity_note"].lower()


def test_tech_stack_does_not_corrupt_external_business_domain_classifier(tmp_path: Path):
    """Heavy AI/LLM/Kafka/pgvector stack MUST NOT override Real Estate or Hospitality domain classification!"""
    # 1. Real Estate app heavily using LangGraph, pgvector, Kafka, Redis, RAG embeddings + plumbing classes
    re_dir = tmp_path / "estate-ai-kafka"
    re_dir.mkdir()
    _write_files(
        re_dir,
        {
            "README.md": (
                "# Estate AI Hub\n\n"
                "Property discovery, BHK apartment listings, residential localities, builders/developers, "
                "and real estate agents & brokers powered internally by LangGraph, OpenAI embeddings, pgvector, Redis, and Kafka."
            ),
            "pyproject.toml": '[project]\ndependencies = ["fastapi", "langgraph", "openai", "pgvector", "kafka-python", "redis"]\n',
            "app/models/domain.py": '''
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
class Base(DeclarativeBase): pass

class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[int] = mapped_column(primary_key=True)
    rera_id: Mapped[str] = mapped_column()

class Broker(Base):
    __tablename__ = "brokers"
    id: Mapped[int] = mapped_column(primary_key=True)
    brokerage_name: Mapped[str] = mapped_column()

class Developer(Base):
    __tablename__ = "developers"
    id: Mapped[int] = mapped_column(primary_key=True)
    builder_name: Mapped[str] = mapped_column()

class Locality(Base):
    __tablename__ = "localities"
    id: Mapped[int] = mapped_column(primary_key=True)
    pincode: Mapped[str] = mapped_column()

class Property(Base):
    __tablename__ = "properties"
    id: Mapped[int] = mapped_column(primary_key=True)
    bhk_config: Mapped[str] = mapped_column()

class PropertyChunk(Base):
    __tablename__ = "property_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)

class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
''',
            "app/api/v1/properties.py": '''
from fastapi import APIRouter
router = APIRouter(prefix="/api/v1")

@router.get("/properties")
def list_properties():
    return []
''',
        },
    )
    _init_git(re_dir)
    re_dom, _, _, _ = _run_domain_pipeline(re_dir, "EstateAIKafka")
    assert re_dom["industry"]["primary_domain_id"] == "real_estate"
    re_terms = {c["term"].lower(): c for c in re_dom["concepts"]}
    assert "agent" in re_terms and "broker" in re_terms and "property" in re_terms
    # Software plumbing MUST be excluded
    assert "property chunk" not in re_terms
    assert "ingestion job" not in re_terms
    assert "v1" not in re_terms
    # Agent -> Real Estate Agent (NOT AI agent!), Broker -> Real Estate Broker (NOT Kafka broker!)
    agent_def = re_terms["agent"]["industry_knowledge"]["real_world_definition"].lower()
    broker_def = re_terms["broker"]["industry_knowledge"]["real_world_definition"].lower()
    assert any(w in agent_def for w in ("real estate", "property", "buyer", "seller", "broker"))
    assert "artificial intelligence" not in agent_def
    assert any(w in broker_def for w in ("real estate", "property", "broker", "buyer", "seller"))
    assert "apache kafka" not in broker_def and "message broker" not in broker_def

    # 2. Hospitality app using LLMs + voice webhooks + ConversationSession/Call plumbing
    hosp_dir = tmp_path / "hotel-voice-ai"
    hosp_dir.mkdir()
    _write_files(
        hosp_dir,
        {
            "README.md": (
                "# Hotel Voice Concierge\n\n"
                "Collects post-checkout hotel guest feedback for hospitality properties using LLM voice orchestration and WhatsApp webhooks."
            ),
            "app/models.py": '''
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
class Base(DeclarativeBase): pass

class Guest(Base):
    __tablename__ = "guests"
    id: Mapped[int] = mapped_column(primary_key=True)
    hotel_room: Mapped[str] = mapped_column()

class Feedback(Base):
    __tablename__ = "feedbacks"
    id: Mapped[int] = mapped_column(primary_key=True)
    rating: Mapped[int] = mapped_column()

class ConversationSession(Base):
    __tablename__ = "conversation_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
''',
        },
    )
    _init_git(hosp_dir)
    hosp_dom, _, _, _ = _run_domain_pipeline(hosp_dir, "HotelVoiceAI")
    assert hosp_dom["industry"]["primary_domain_id"] == "hospitality"
    hosp_terms = {c["term"].lower(): c for c in hosp_dom["concepts"]}
    assert "guest" in hosp_terms
    assert "conversation session" not in hosp_terms
    guest_def = hosp_terms["guest"]["industry_knowledge"]["real_world_definition"].lower()
    assert any(w in guest_def for w in ("hospitality", "guest", "host", "visitor", "hotel", "lodging"))

