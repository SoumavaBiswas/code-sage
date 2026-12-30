"""3-Phase LangGraph Autonomous Domain Research Agent.

Implements the exact sequence:
  Phase A: Understand the software system -> build a Business-Domain Hypothesis from repo evidence.
  Phase B: Autonomous Web Research -> search reliable external industry sources (regulators,
           associations, standards bodies, official docs, reputable references), cross-check,
           and persist reusable Industry Knowledge into PostgreSQL (`domain_knowledge_entries`).
  Phase C: Build Project-Specific Domain Knowledge (`project_domain_concepts`) with strict
           3-layer separation:
             1. Industry Knowledge (externally researched + source URLs + authority tiers + dates)
             2. Project Knowledge (repository implementation + implemented vs unimplemented parts)
             3. Engineering Interpretation (architectural implications & concrete gaps)

ZERO hardcoded industry concept dictionaries. Never confuses external industry processes with
functionality actually implemented in the codebase.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    CodeEntity,
    CodeRelationship,
    DomainKnowledgeEntry,
    GlossaryEntry,
    Project,
    ProjectDomainConcept,
    Repository,
    User,
)
from app.services.analyzers.business_domain_classifier import (
    BUSINESS_INDUSTRY_TAXONOMY,
    build_domain_search_queries,
    classify_business_domain,
)
from app.services.llm_gateway import call_llm_json
from app.services.web_research_client import ResearchSource, WebResearchClient

# Software / technical plumbing words that are NEVER external business-domain concepts!
SOFTWARE_PLUMBING_TOKENS = {
    "chunk", "chunks", "ingestion", "processing", "stage", "stages", "job", "jobs",
    "outbox", "processed", "event", "events", "session", "sessions", "message", "messages",
    "turn", "turns", "simulate", "simulation", "llm", "llms", "ai", "rag", "vector",
    "embedding", "embeddings", "integration", "integrations", "webhook", "webhooks",
    "token", "tokens", "cache", "queue", "worker", "workers", "index", "image", "images",
    "file", "files", "document", "documents", "source", "log", "logs", "audit", "metric",
    "metrics", "config", "configuration", "migration", "health", "healthcheck", "ping",
    "auth", "authenticated", "login", "me", "user", "users", "admin",
    "facets", "facet", "chat", "search", "sync", "retry", "upload", "download", "sample",
    "exotel", "whatsapp", "twilio", "openai", "gemini", "groq", "anthropic", "redis",
    "postgres", "kafka", "celery", "docker", "nginx", "api", "endpoint", "route", "status",
    "state", "enum", "error", "exception", "notification", "sms", "email", "audio",
    "transcript", "provider_config", "system_config", "rate_limit", "usage",
    "v1", "v2", "v3", "context", "intent", "decision", "transition", "result", "results",
    "analysis", "conversation", "call", "asset", "assets", "callback", "payload",
    "metadata", "setting", "settings", "prompt", "prompts", "schema", "schemas",
    "orchestrator", "analyzer", "analyser", "evaluator", "observer", "mock", "stub", "fake",
    "fixture", "workflow", "workflows", "pipeline", "pipelines", "analytic", "analytics",
    "label", "labels", "sentiment", "discovery", "extractor", "parser", "processor",
    "validator", "formatter", "serializer", "dispatcher", "scheduler", "runner", "executor",
    "tracker", "monitor", "logger", "middleware", "guard", "decorator", "mixin", "base",
    "abstract", "interface", "protocol", "registry", "store", "gateway", "bridge",
    "proxy", "wrapper", "mapper", "converter", "transformer", "generator", "renderer",
    "inspector", "checker", "scanner", "crawler", "indexer", "retriever", "ranker",
    "scorer", "classifier", "predictor", "controller", "resolver", "resize", "eligibility",
}

def _singularize_word(word: str) -> str:
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("ses") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w

# Lightweight industry signal taxonomy used ONLY in Phase A to form an initial domain hypothesis
# from repository evidence (NEVER used as hardcoded definitions — definitions come from web research!)
INDUSTRY_HYPOTHESIS_SIGNALS: dict[str, dict[str, Any]] = {
    "real_estate": {
        "display_name": "Real Estate & Property Services",
        "search_context": "real estate property brokerage",
        "strong": ("mls", "escrow", "realtor", "appraisal", "landlord", "real_estate", "real estate", "property_listing", "brokerage"),
        "signals": ("property", "listing", "broker", "lease", "tenant", "mortgage", "showing", "closing", "parcel", "commission", "buyer", "seller", "valuation"),
    },
    "finance": {
        "display_name": "Banking & Financial Services",
        "search_context": "finance banking lending",
        "strong": ("amortization", "repayment", "principal", "borrower", "lender", "ledger", "debt", "underwriting", "settlement", "interest_rate"),
        "signals": ("loan", "interest", "equity", "collateral", "disbursement", "credit", "debit", "portfolio", "invoice", "balance", "payment", "treasury", "delinquency"),
    },
    "healthcare": {
        "display_name": "Healthcare & Clinical Systems",
        "search_context": "healthcare clinical medicine",
        "strong": ("patient", "fhir", "hl7", "icd10", "diagnosis", "prescription", "clinician", "ehr", "encounter", "medical"),
        "signals": ("physician", "triage", "emr", "formulary", "referral", "ward", "appointment", "clinical", "lab_result", "hospital"),
    },
    "insurance": {
        "display_name": "Insurance & Risk Underwriting",
        "search_context": "insurance underwriting policy",
        "strong": ("policyholder", "deductible", "premium", "actuary", "adjuster", "endorsement", "insurtech", "insurance", "underwriter"),
        "signals": ("policy", "claim", "underwriting", "beneficiary", "coverage", "rider", "insured", "carrier", "fnol"),
    },
    "ecommerce": {
        "display_name": "E-Commerce & Retail",
        "search_context": "ecommerce retail commerce",
        "strong": ("sku", "storefront", "cart", "checkout", "merchandising", "fulfillment", "ecommerce", "e-commerce"),
        "signals": ("catalog", "order", "inventory", "merchant", "refund", "coupon", "promotion", "wishlist", "product", "price"),
    },
    "logistics": {
        "display_name": "Logistics & Supply Chain",
        "search_context": "logistics freight supply chain",
        "strong": ("waybill", "consignment", "freight", "customs", "manifest", "pallet", "shipment", "supply_chain", "logistics"),
        "signals": ("carrier", "warehouse", "dispatch", "fleet", "tracking", "route", "parcel", "dock", "delivery"),
    },
    "hospitality": {
        "display_name": "Travel & Hospitality",
        "search_context": "hospitality hotel travel",
        "strong": ("hotel", "concierge", "folio", "occupancy", "check_in", "itinerary", "hospitality", "guest"),
        "signals": ("reservation", "booking", "room", "rate_plan", "stay", "feedback", "property"),
    },
    "telecom": {
        "display_name": "Telecommunications",
        "search_context": "telecommunications telephony",
        "strong": ("cdr", "sip", "pbx", "ivr", "roaming", "telephony", "telecom", "subscriber"),
        "signals": ("sim", "trunk", "bandwidth", "provisioning", "call", "sms", "carrier"),
    },
    "manufacturing": {
        "display_name": "Manufacturing & Industrial Operations",
        "search_context": "manufacturing industrial ERP",
        "strong": ("bom", "work_order", "shop_floor", "bill_of_materials", "manufacturing", "assembly_line"),
        "signals": ("assembly", "lot", "batch", "yield", "quality_control", "supplier", "plant", "maintenance", "scrap"),
    },
    "education": {
        "display_name": "Education & Learning Systems",
        "search_context": "education learning LMS",
        "strong": ("curriculum", "enrollment", "gradebook", "transcript", "rubric", "cohort", "student", "learner"),
        "signals": ("course", "lesson", "assessment", "quiz", "instructor", "mastery", "glossary"),
    },
    "saas_enterprise": {
        "display_name": "SaaS & Enterprise Software",
        "search_context": "enterprise SaaS software",
        "strong": ("tenant", "entitlement", "rbac", "subscription", "multi_tenant", "saas"),
        "signals": ("workspace", "seat", "organization", "webhook", "audit_log", "plan", "billing", "api_key"),
    },
    "ai_dev_platform": {
        "display_name": "AI & Developer Platforms",
        "search_context": "artificial intelligence software engineering",
        "strong": ("llm", "embedding", "pgvector", "langgraph", "pytorch", "mlflow", "inference", "prompt", "dataset"),
        "signals": ("vector", "rag", "pipeline", "model", "training", "feature", "token", "evaluation"),
    },
}

# Known cross-industry overloaded terms (used purely to detect ambiguity when domain is unclear!)
OVERLOADED_TERMS = {"agent", "policy", "claim", "property", "carrier", "provider", "order", "account", "booking", "portfolio"}

TECHNICAL_NOISE = {
    "base", "declarativebase", "basemodel", "config", "settings", "router", "app", "main",
    "utils", "helper", "helpers", "middleware", "logger", "database", "session", "client",
    "request", "response", "schema", "error", "exception", "test", "mock", "fixture",
    "index", "page", "layout", "component", "props", "state", "store", "hook", "api",
    "server", "worker", "task", "handler", "controller", "service", "repository", "dto",
    "init", "types", "constants", "enums", "status", "health", "metrics", "user", "users",
}


class DomainResearchState(TypedDict, total=False):
    hypothesis: dict[str, Any]
    candidate_concepts: list[dict[str, Any]]
    industry_overview: dict[str, Any]
    industry_workflows: list[dict[str, Any]]
    researched_entries: dict[str, dict[str, Any]]
    research_stats: dict[str, Any]
    final_domain_intelligence: dict[str, Any]


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:120] or "concept"


def _split_words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    spaced = re.sub(r"[_\-./]+", " ", spaced)
    return [w.lower() for w in spaced.split() if len(w) >= 2]


def _humanize(raw: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw).replace("_", " ").replace("-", " ")
    acronyms = {"sku", "bom", "mls", "ehr", "emr", "fhir", "hl7", "cdr", "sip", "rbac", "api", "llm", "rag", "kpi", "sla", "npi", "bhk", "apr", "emi", "roi", "kyc", "aml", "rera"}
    return " ".join(w.upper() if w.lower() in acronyms else w.capitalize() for w in spaced.split() if w) or raw


def _detect_geography_hint(text: str) -> str | None:
    low = text.lower()
    for pattern, geo in [
        (r"\b(india|rbi|sebi|rera|gst|inr|upi)\b", "India"),
        (r"\b(united states|u\.s\.|cfpb|sec\.gov|hipaa|finra|mls|usd)\b", "United States"),
        (r"\b(united kingdom|uk|fca|hmrc|gbp|nhs)\b", "United Kingdom"),
        (r"\b(european union|gdpr|sepa|eur|esma)\b", "European Union"),
    ]:
        if re.search(pattern, low):
            return geo
    return None


def _extract_sentences(text: str, max_sentences: int = 3, max_chars: int = 520) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ""
    # Split cleanly into sentences while avoiding abbreviations like U.S.
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", cleaned)
    chosen: list[str] = []
    total = 0
    for s in parts:
        s = s.strip()
        if len(s) < 25:
            continue
        if total + len(s) > max_chars and chosen:
            break
        chosen.append(s)
        total += len(s)
        if len(chosen) >= max_sentences:
            break
    return " ".join(chosen) or cleaned[:max_chars]


def _extract_workflow_sentences(text: str, max_chars: int = 480) -> str:
    """Pull operational / process / lifecycle sentences from retrieved authoritative text."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", cleaned)
    process_markers = (
        "process", "workflow", "transaction", "typically", "involves", "represents", "between",
        "repay", "calculat", "submit", "manage", "collect", "deliver", "underwrit", "negotiate",
        "listing", "contract", "buyer", "seller", "borrower", "lender", "patient", "policy",
        "shipment", "order", "stage", "step", "lifecycle", "obligat", "responsib",
    )
    picked = [s.strip() for s in parts if len(s.strip()) >= 35 and any(m in s.lower() for m in process_markers)]
    if picked:
        return " ".join(picked[:3])[:max_chars]
    return _extract_sentences(cleaned[220:] if len(cleaned) > 320 else cleaned, max_sentences=2, max_chars=max_chars)


def _extract_related_terms_from_text(text: str, exclude_term: str, project_terms: list[str]) -> list[str]:
    low = text.lower()
    ex = exclude_term.lower()
    found: list[str] = []
    for pt in project_terms:
        if pt.lower() != ex and pt.lower() in low and pt not in found:
            found.append(pt)
    # Also detect capitalized multi-word or domain phrases frequently mentioned in retrieved sources
    for m in re.finditer(r"\b([A-Z][a-z]{3,}(?:\s+[A-Z][a-z]{3,})?)\b", text):
        cand = m.group(1)
        if cand.lower() not in (ex, "the", "this", "that", "these", "when", "where", "while", "also", "such", "many", "most", "some", "other", "united", "states"):
            if cand not in found and len(found) < 7:
                found.append(cand)
    return found[:7]


def _synthesize_from_web_sources(
    *,
    concept_name: str,
    industry_name: str,
    sources: list[ResearchSource],
    project_terms: list[str],
    db: Session,
    user: User | None,
    project_id: str,
    is_overview: bool = False,
) -> dict[str, Any]:
    """Extract grounded industry knowledge strictly from retrieved external sources (never fabricated)."""
    if not sources:
        return {
            "real_world_definition": f"External web research did not return authoritative sources for '{concept_name}' in {industry_name}; confirm its exact industry definition with stakeholders.",
            "practical_explanation": "No external sources were retrieved (offline or unavailable).",
            "real_world_workflow": "",
            "why_it_exists": "",
            "who_uses_it": "",
            "related_concepts": [t for t in project_terms if t.lower() != concept_name.lower()][:5],
            "confidence": 0.25,
            "evidence_classification": "unverified_offline",
        }

    combined_text = "\n\n".join(f"[{s.authority_label} — {s.title} ({s.url})]\n{s.excerpt}" for s in sources[:3])

    # Optional LLM synthesis strictly grounded in the retrieved web excerpts (when user has an active API key)
    llm_out = call_llm_json(
        system_prompt=(
            "You are an Industry Domain Researcher synthesizing real-world business knowledge STRICTLY from the provided "
            "retrieved web sources.\n"
            "CRITICAL RULES:\n"
            "1. Ground every statement in the retrieved source excerpts—do NOT invent facts unsupported by the sources.\n"
            "2. Explain what the concept means in the real-world industry (roles, distinctions from adjacent roles, business workflow).\n"
            "3. Never confuse software implementation with real-world industry definitions.\n"
            "4. Return JSON: {\"real_world_definition\": \"2-3 clear sentences\", \"practical_explanation\": \"2-3 sentences with a concrete real-world example\", "
            "\"real_world_workflow\": \"2-3 sentences describing how this works in industry operations\", "
            "\"why_it_exists\": \"1 sentence\", \"who_uses_it\": \"1 sentence\", \"related_concepts\": [\"...\"]}."
        ),
        user_prompt=(
            f"Industry: {industry_name}\n"
            f"{'Topic: Industry Operations Overview' if is_overview else f'Concept to explain in {industry_name} context: {concept_name}'}\n\n"
            f"Retrieved External Sources:\n{combined_text[:3500]}"
        ),
        workflow_name="domain_web_research_synthesis",
        user=user,
        project_id=project_id,
        db=db,
        max_tokens=900,
    )

    best_rank = min(s.authority_rank for s in sources)
    source_conf = round(min(0.95, 0.65 + (0.12 if len(sources) >= 2 else 0.0) + (0.15 if best_rank <= 3 else 0.05)), 2)
    ev_class = "authoritative_web_researched" if best_rank <= 3 else "web_researched_reference"

    if llm_out and isinstance(llm_out, dict) and llm_out.get("real_world_definition"):
        return {
            "real_world_definition": str(llm_out["real_world_definition"]),
            "practical_explanation": str(llm_out.get("practical_explanation") or _extract_sentences(sources[0].excerpt, 2)),
            "real_world_workflow": str(llm_out.get("real_world_workflow") or _extract_workflow_sentences(sources[0].excerpt)),
            "why_it_exists": str(llm_out.get("why_it_exists") or ""),
            "who_uses_it": str(llm_out.get("who_uses_it") or ""),
            "related_concepts": [str(x) for x in (llm_out.get("related_concepts") or [])[:7]]
            or _extract_related_terms_from_text(combined_text, concept_name, project_terms),
            "confidence": source_conf,
            "evidence_classification": ev_class,
        }

    # Deterministic, zero-hallucination extraction directly from retrieved external source excerpts
    primary_excerpt = sources[0].excerpt
    secondary_excerpt = sources[1].excerpt if len(sources) > 1 else primary_excerpt
    definition = _extract_sentences(primary_excerpt, max_sentences=3, max_chars=520)
    workflow_txt = _extract_workflow_sentences(primary_excerpt + " " + secondary_excerpt, max_chars=480)
    practical = (
        _extract_sentences(secondary_excerpt, max_sentences=2, max_chars=380)
        if secondary_excerpt != primary_excerpt
        else _extract_sentences(primary_excerpt[len(definition) :].strip() or primary_excerpt, max_sentences=2, max_chars=380)
    )

    return {
        "real_world_definition": definition,
        "practical_explanation": practical or definition,
        "real_world_workflow": workflow_txt,
        "why_it_exists": f"Established concept in {industry_name} documented by {sources[0].authority_label} ({sources[0].title}).",
        "who_uses_it": f"Stakeholders and participants operating within {industry_name}.",
        "related_concepts": _extract_related_terms_from_text(combined_text, concept_name, project_terms),
        "confidence": source_conf,
        "evidence_classification": ev_class,
    }


def _build_industry_context_query(term: str, industry_id: str, search_context: str, geography: str | None) -> str:
    """Construct crisp, industry-scoped research queries (2–4 high-signal words; never raw ambiguous words)."""
    # Keep only the first 2 industry context words not already inside the term
    ctx_words = [w for w in search_context.split() if w.lower() not in term.lower()][:2]
    return f"{term} {' '.join(ctx_words)}".strip()


def run_autonomous_domain_research(
    *,
    db: Session,
    project: Project,
    user: User | None,
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
    domain_models: list[dict[str, Any]],
    components: list[dict[str, Any]],
    workflows: list[dict[str, Any]],
    docs_text: str,
    force_refresh: bool = False,
    web_client: WebResearchClient | None = None,
) -> dict[str, Any]:
    """Run the 3-Phase LangGraph Autonomous Domain Research Agent."""
    client = web_client or WebResearchClient()

    # ------------------------------------------------------------------
    # PHASE A: Understand the Software System -> External Business Domain Classifier
    # ------------------------------------------------------------------
    def phase_a_understand_project(state: DomainResearchState) -> DomainResearchState:
        override = (project.architecture_summary or {}).get("business_domain_override")
        hypothesis = classify_business_domain(
            db=db,
            project=project,
            user=user,
            entities=entities,
            domain_models=domain_models,
            docs_text=docs_text,
            industry_override=override,
        )
        industry_id = hypothesis["primary_domain_id"]
        spec = BUSINESS_INDUSTRY_TAXONOMY.get(industry_id)

        # Discover ONLY genuine external business-domain concepts (strictly excluding software plumbing!)
        cands: dict[str, dict[str, Any]] = {}
        tech_suffixes = {
            "service", "controller", "model", "schema", "repository", "repo", "manager",
            "handler", "router", "page", "component", "dto", "record", "entity", "table",
            "client", "adapter", "factory", "builder", "helper", "util", "utils", "view",
            "detail", "summary", "create", "update", "delete", "list", "item", "response", "request",
        }

        def _is_software_plumbing(words_list: list[str]) -> bool:
            if not words_list:
                return True
            if all(len(w) <= 1 or w.isdigit() or re.fullmatch(r"v\d+", w) for w in words_list):
                return True
            if len(words_list) == 1 and (words_list[0] in TECHNICAL_NOISE or words_list[0] in SOFTWARE_PLUMBING_TOKENS):
                return True
            # Multi-word names containing pipeline/plumbing terms (e.g. "property_chunk", "ingestion_job", "conversation_session", "whatsapp_message")
            if any(w in SOFTWARE_PLUMBING_TOKENS or re.fullmatch(r"v\d+", w) for w in words_list):
                return True
            return False

        def _add_cand(raw_name: str, src_kind: str, fp: str | None, sym: str | None, line: int | None, fields: list[str] | None = None, doc: str | None = None, weight: int = 1):
            w_list = _split_words(raw_name)
            if not w_list:
                return
            trimmed = list(w_list)
            while len(trimmed) > 1 and trimmed[-1] in tech_suffixes:
                trimmed.pop()
            # Singularize final word so Properties/Property & Calls/Call merge cleanly!
            trimmed[-1] = _singularize_word(trimmed[-1])
            if _is_software_plumbing(trimmed):
                return
            norm = "_".join(trimmed)
            item = cands.setdefault(
                norm,
                {
                    "term": _humanize(norm),
                    "slug": _slugify(norm),
                    "norm_key": norm,
                    "words": trimmed,
                    "weight": 0,
                    "code_refs": [],
                    "fields": [],
                    "docstrings": [],
                    "model_names": [],
                    "workflow_names": [],
                    "component_names": [],
                },
            )
            item["weight"] += weight
            if fp:
                ref = {"file_path": fp, "symbol": sym, "start_line": line or 1}
                if ref not in item["code_refs"] and len(item["code_refs"]) < 5:
                    item["code_refs"].append(ref)
            if fields:
                for f in fields:
                    if f not in item["fields"] and len(item["fields"]) < 10:
                        item["fields"].append(f)
            if doc and doc.strip():
                d0 = doc.strip().splitlines()[0][:240]
                if d0 not in item["docstrings"]:
                    item["docstrings"].append(d0)
            if src_kind == "domain_model" and raw_name not in item["model_names"]:
                item["model_names"].append(raw_name)

        # 1. Domain Models (highest signal — excluding plumbing like PropertyChunk / IngestionJob / ConversationSession!)
        for m in domain_models:
            _add_cand(m["name"], "domain_model", m["file_path"], m["name"], m.get("start_line"), fields=m.get("fields"), doc=m.get("docstring"), weight=12)

        # 2. Domain Classes & Enums (only business concepts, never technical helpers or test mocks)
        def _is_test_path(fp: str | None) -> bool:
            low = (fp or "").replace("\\", "/").lower()
            return any(tok in low for tok in ("/tests/", "/test/", "/__tests__/", "/mocks/", ".test.", ".spec.", "/test_", "_test.py"))

        for e in entities:
            if _is_test_path(e.file_path):
                continue
            if e.entity_type in ("class", "enum"):
                if (e.metadata_json or {}).get("classification") in ("infrastructure", "api_schema", "frontend_type", "error_type", "integration"):
                    continue
                _add_cand(e.name, e.entity_type, e.file_path, e.name, e.start_line, fields=(e.metadata_json or {}).get("fields"), doc=e.docstring, weight=5)
            elif e.entity_type == "endpoint":
                route = str((e.metadata_json or {}).get("route_path") or "")
                for seg in route.split("/"):
                    seg = seg.strip()
                    if seg and not seg.startswith(("{", ":")):
                        _add_cand(seg, "api_contract", e.file_path, e.name, e.start_line, doc=e.docstring, weight=3)

        # 3. Also mine verified domain concepts evidenced in README or model fields (e.g., Listing, Floor Plan, BHK, Hotel, Principal, Deductible)
        if spec:
            docs_and_fields = (docs_text + " " + " ".join(f for m in domain_models for f in (m.get("fields") or []))).lower()
            for hint_term in spec.concept_search_hints.keys():
                if len(hint_term) >= 3 and re.search(rf"\b{re.escape(hint_term)}s?\b", docs_and_fields):
                    norm_h = _slugify(hint_term).replace("-", "_")
                    if norm_h not in cands:
                        # Attach to the most relevant model file or README
                        anchor_fp = next((m["file_path"] for m in domain_models if hint_term in " ".join(m.get("fields") or []).lower()), None)
                        _add_cand(hint_term, "domain_evidence", anchor_fp, None, 1, weight=6)

        # Connect candidate concepts to discovered workflows & architecture components
        for item in cands.values():
            w_set = set(item["words"])
            ref_files = {r["file_path"] for r in item["code_refs"]}
            for wf in workflows:
                wf_blob = f"{wf['name']} {wf.get('business_scenario', '')} {' '.join(s['component'] for s in wf.get('stages', []))}".lower()
                if any(w in wf_blob for w in w_set if len(w) >= 3) and wf["name"] not in item["workflow_names"]:
                    item["workflow_names"].append(wf["name"])
            for comp in components:
                c_files = set(comp.get("repository_mapping", {}).get("key_files", []))
                if (c_files & ref_files) and comp["name"] not in item["component_names"]:
                    item["component_names"].append(comp["name"])

        # Prefer verified domain models, domain classes, and industry-evidenced terms (weight >= 5)
        # over raw HTTP route action segments (like /overview, /cancel, /run, /ready) whenever >= 3 strong concepts exist!
        strong_cands = [c for c in cands.values() if c["weight"] >= 5]
        pool = strong_cands if len(strong_cands) >= 3 else list(cands.values())
        ranked_cands = sorted(pool, key=lambda x: (x["weight"], len(x["code_refs"])), reverse=True)[:10]
        return {"hypothesis": hypothesis, "candidate_concepts": ranked_cands}

    # ------------------------------------------------------------------
    # PHASE B: Autonomous Domain-Scoped Web Research (Cached in PostgreSQL Domain KB)
    # ------------------------------------------------------------------
    def phase_b_autonomous_web_research(state: DomainResearchState) -> DomainResearchState:
        hyp = state["hypothesis"]
        cands = state["candidate_concepts"]
        industry_id = hyp["primary_domain_id"]
        industry_name = hyp["primary_domain"]
        search_phrase = hyp.get("search_phrase") or hyp.get("search_context") or ""
        industry_noun = hyp.get("industry_noun") or search_phrase
        geography = hyp.get("geography")
        now = datetime.now(timezone.utc)
        ttl_delta = timedelta(days=settings.DOMAIN_RESEARCH_CACHE_TTL_DAYS)
        project_terms = [c["term"] for c in cands]

        stats = {
            "provider": client.active_provider_name(),
            "web_research_enabled": settings.ENABLE_DOMAIN_WEB_RESEARCH,
            "cache_hits": 0,
            "live_web_searches": 0,
            "queries_executed": [],
            "total_sources_cited": 0,
            "retrieved_at": now.isoformat(),
        }

        if industry_id == "ambiguous":
            return {
                "industry_overview": {
                    "summary": hyp["domain_description"],
                    "real_world_workflow": "",
                    "sources": [],
                    "cache_status": "skipped_ambiguous",
                },
                "industry_workflows": [],
                "researched_entries": {},
                "research_stats": stats,
            }

        def _get_or_research(
            concept_slug: str,
            concept_name: str,
            queries: list[str],
            entry_kind: str,
        ) -> tuple[DomainKnowledgeEntry | None, bool]:
            primary_q = queries[0]
            existing = db.scalar(
                select(DomainKnowledgeEntry).where(
                    DomainKnowledgeEntry.industry_slug == industry_id,
                    DomainKnowledgeEntry.concept_slug == concept_slug,
                )
            )
            if (
                existing is not None
                and not force_refresh
                and existing.sources
                and (existing.expires_at is None or existing.expires_at > now)
            ):
                stats["cache_hits"] += 1
                return existing, True

            stats["live_web_searches"] += 1
            stats["queries_executed"].append(primary_q)
            sources = client.search(
                primary_q,
                max_results=3,
                concept_name=concept_name,
                domain_id=industry_id,
                industry_noun=industry_noun,
                fallback_queries=queries[1:],
            )
            synth = _synthesize_from_web_sources(
                concept_name=concept_name,
                industry_name=industry_name,
                sources=sources,
                project_terms=project_terms,
                db=db,
                user=user,
                project_id=project.id,
                is_overview=(entry_kind == "industry_overview"),
            )
            sources_json = [s.to_dict() for s in sources[:5]]

            if existing is None:
                existing = DomainKnowledgeEntry(
                    industry_slug=industry_id,
                    industry_name=industry_name,
                    subdomain=hyp.get("subdomain"),
                    geography=geography,
                    concept_name=concept_name,
                    concept_slug=concept_slug,
                    entry_kind=entry_kind,
                    real_world_definition=synth["real_world_definition"],
                    practical_explanation=synth["practical_explanation"],
                    real_world_workflow=synth["real_world_workflow"],
                    why_it_exists=synth["why_it_exists"],
                    who_uses_it=synth["who_uses_it"],
                    related_concepts=synth["related_concepts"],
                    sources=sources_json,
                    research_queries=queries[:2],
                    research_provider=client.active_provider_name(),
                    confidence=synth["confidence"],
                    evidence_classification=synth["evidence_classification"],
                    retrieved_at=now,
                    expires_at=now + ttl_delta,
                )
                db.add(existing)
            else:
                existing.industry_name = industry_name
                existing.subdomain = hyp.get("subdomain")
                existing.geography = geography
                existing.real_world_definition = synth["real_world_definition"]
                existing.practical_explanation = synth["practical_explanation"]
                existing.real_world_workflow = synth["real_world_workflow"]
                existing.why_it_exists = synth["why_it_exists"]
                existing.who_uses_it = synth["who_uses_it"]
                existing.related_concepts = synth["related_concepts"]
                existing.sources = sources_json
                existing.research_queries = queries[:2]
                existing.research_provider = client.active_provider_name()
                existing.confidence = synth["confidence"]
                existing.evidence_classification = synth["evidence_classification"]
                existing.retrieved_at = now
                existing.expires_at = now + ttl_delta
                db.add(existing)
            db.flush()
            return existing, False

        # 1. Research Industry Overview & Real-World Business Operations (cached per industry!)
        overview_queries = [f"{search_phrase} industry", search_phrase or industry_name]
        ov_entry, ov_cached = _get_or_research(
            concept_slug="__industry_overview__",
            concept_name=industry_name,
            queries=overview_queries,
            entry_kind="industry_overview",
        )
        industry_overview = {
            "summary": ov_entry.real_world_definition if ov_entry else hyp["domain_description"],
            "real_world_workflow": ov_entry.real_world_workflow if ov_entry else "",
            "sources": ov_entry.sources if ov_entry else [],
            "cache_status": "cache_hit" if ov_cached else "live_web_research",
            "retrieved_at": ov_entry.retrieved_at.isoformat() if ov_entry else now.isoformat(),
        }

        # 2. Research prioritized business concepts strictly in the classified external industry!
        researched_entries: dict[str, dict[str, Any]] = {}
        max_concepts = max(1, min(settings.DOMAIN_RESEARCH_MAX_CONCEPTS, 10))
        unique_urls: set[str] = {s["url"] for s in (industry_overview.get("sources") or []) if s.get("url")}

        for cand in cands[:max_concepts]:
            queries = build_domain_search_queries(cand["term"], industry_id, search_phrase, industry_noun)
            entry, was_cached = _get_or_research(
                concept_slug=cand["slug"],
                concept_name=cand["term"],
                queries=queries,
                entry_kind="concept",
            )
            if entry:
                for src in entry.sources or []:
                    if src.get("url"):
                        unique_urls.add(src["url"])
                researched_entries[cand["slug"]] = {
                    "kb_entry_id": entry.id,
                    "concept_name": entry.concept_name,
                    "real_world_definition": entry.real_world_definition,
                    "practical_explanation": entry.practical_explanation,
                    "real_world_workflow": entry.real_world_workflow,
                    "why_it_exists": entry.why_it_exists,
                    "who_uses_it": entry.who_uses_it,
                    "related_concepts": entry.related_concepts or [],
                    "sources": entry.sources or [],
                    "research_queries": entry.research_queries or [],
                    "confidence": entry.confidence,
                    "evidence_classification": entry.evidence_classification,
                    "cache_status": "cache_hit" if was_cached else "live_web_research",
                    "retrieved_at": entry.retrieved_at.isoformat() if entry.retrieved_at else now.isoformat(),
                }

        # 3. Build Industry Business Workflows vs. Implemented Codebase comparison
        industry_workflows: list[dict[str, Any]] = []
        if industry_overview.get("real_world_workflow"):
            industry_workflows.append(
                {
                    "workflow_name": f"{industry_name} — Core Real-World Process",
                    "industry_process": industry_overview["real_world_workflow"],
                    "implemented_in_project": [w["name"] for w in workflows[:5]],
                    "not_observed_note": (
                        "External industry operations frequently include regulatory filings, offline approvals, or settlement steps "
                        "not implemented in this repository—always verify which steps belong to this software vs. manual/external systems."
                    ),
                    "sources": (industry_overview.get("sources") or [])[:3],
                }
            )
        for slug, re_data in list(researched_entries.items())[:3]:
            if re_data.get("real_world_workflow"):
                matching_wf = [w["name"] for w in workflows if re_data["concept_name"].lower() in (w["name"] + " " + w.get("business_scenario", "")).lower()]
                industry_workflows.append(
                    {
                        "workflow_name": f"{re_data['concept_name']} Lifecycle in {industry_name}",
                        "industry_process": re_data["real_world_workflow"],
                        "implemented_in_project": matching_wf[:4],
                        "not_observed_note": (
                            f"Observed in codebase via {', '.join(matching_wf[:3])}."
                            if matching_wf
                            else f"No direct top-level endpoint/workflow named after `{re_data['concept_name']}` was observed; check internal services/models."
                        ),
                        "sources": (re_data.get("sources") or [])[:2],
                    }
                )

        stats["total_sources_cited"] = len(unique_urls)
        db.flush()
        return {
            "industry_overview": industry_overview,
            "industry_workflows": industry_workflows,
            "researched_entries": researched_entries,
            "research_stats": stats,
        }

    # ------------------------------------------------------------------
    # PHASE C: Combine Repository Evidence + Researched Knowledge (3-Layer Separation)
    # ------------------------------------------------------------------
    def phase_c_build_project_domain_model(state: DomainResearchState) -> DomainResearchState:
        hyp = state["hypothesis"]
        cands = state["candidate_concepts"]
        researched = state.get("researched_entries") or {}
        industry_id = hyp["primary_domain_id"]
        industry_name = hyp["primary_domain"]

        model_by_name = {m["name"].lower(): m for m in domain_models}
        existing_proj_rows = {
            row.concept_slug: row
            for row in db.scalars(
                select(ProjectDomainConcept).where(ProjectDomainConcept.project_id == project.id)
            ).all()
        }

        concepts_out: list[dict[str, Any]] = []
        active_slugs: set[str] = set()

        for cand in cands[:12]:
            slug = cand["slug"]
            term = cand["term"]
            active_slugs.add(slug)
            re_data = researched.get(slug)

            # Check cross-industry ambiguity honestly!
            is_overloaded = any(w in OVERLOADED_TERMS for w in ([cand["norm_key"]] + cand["words"]))
            ambiguity_note: str | None = None
            if is_overloaded and industry_id == "ambiguous":
                ambiguity_note = (
                    f"Ambiguous term: '{term}' carries very different meanings across industries (e.g., Real Estate, Insurance, Healthcare, AI Software, Logistics). "
                    "Repository evidence did not conclusively identify the business vertical—confirm its exact real-world meaning before assuming business rules."
                )
            elif is_overloaded and re_data:
                ambiguity_note = (
                    f"Researched & disambiguated in **{industry_name}** context based on verified repository evidence "
                    f"({', '.join(hyp.get('evidence_signals', [])[:4])})."
                )

            # Layer 1: Industry Knowledge (externally researched ONLY)
            if re_data:
                industry_knowledge = {
                    "industry": industry_name,
                    "subdomain": hyp.get("subdomain"),
                    "real_world_definition": re_data["real_world_definition"],
                    "practical_explanation": re_data["practical_explanation"],
                    "real_world_workflow": re_data["real_world_workflow"],
                    "why_it_exists": re_data["why_it_exists"],
                    "who_uses_it": re_data["who_uses_it"],
                    "related_concepts": re_data["related_concepts"],
                    "sources": re_data["sources"],
                    "research_queries": re_data["research_queries"],
                    "confidence": re_data["confidence"],
                    "evidence_classification": re_data["evidence_classification"],
                    "cache_status": re_data["cache_status"],
                    "retrieved_at": re_data["retrieved_at"],
                }
            else:
                industry_knowledge = {
                    "industry": industry_name,
                    "subdomain": hyp.get("subdomain"),
                    "real_world_definition": (
                        f"Domain context is currently ambiguous for '{term}'; external industry research was deferred until business domain evidence is confirmed."
                        if industry_id == "ambiguous"
                        else f"'{term}' appears in `{project.name}` ({industry_name}) without external web research attached yet."
                    ),
                    "practical_explanation": "Confirm the real-world industry meaning with domain stakeholders.",
                    "real_world_workflow": "",
                    "why_it_exists": "Requires domain verification.",
                    "who_uses_it": "Project stakeholders.",
                    "related_concepts": [c["term"] for c in cands if c["slug"] != slug][:4],
                    "sources": [],
                    "research_queries": [],
                    "confidence": 0.3,
                    "evidence_classification": "ambiguous_unresearched" if industry_id == "ambiguous" else "repo_observed_only",
                    "cache_status": "not_researched",
                    "retrieved_at": None,
                }

            # Layer 2: Project Knowledge (strictly derived from THIS repository's AST & docs!)
            m_info = next((model_by_name[mn.lower()] for mn in cand["model_names"] if mn.lower() in model_by_name), None)
            app_parts: list[str] = []
            implemented_parts: list[str] = []
            if m_info:
                fld_str = ", ".join(f"`{f}`" for f in (m_info.get("fields") or [])[:6])
                app_parts.append(
                    f"Modeled as persistent entity `{m_info['name']}` in `{m_info['file_path']}`"
                    + (f" with fields {fld_str}" if fld_str else "")
                    + "."
                )
                implemented_parts.append(f"Persistent data model `{m_info['name']}` ({m_info['file_path']})")
                if m_info.get("created_by"):
                    app_parts.append(f"Created by `{m_info['created_by'][0]}`.")
                    implemented_parts.append(f"Creation path in `{m_info['created_by'][0]}`")
                if m_info.get("updated_by"):
                    app_parts.append(f"Updated by `{m_info['updated_by'][0]}`.")
                    implemented_parts.append(f"Update path in `{m_info['updated_by'][0]}`")
            elif cand["code_refs"]:
                r0 = cand["code_refs"][0]
                app_parts.append(f"Implemented via `{r0.get('symbol') or term}` in `{r0['file_path']}` (line {r0.get('start_line', 1)}).")
                implemented_parts.append(f"Code symbol `{r0.get('symbol') or term}` in `{r0['file_path']}`")
            if cand["workflow_names"]:
                app_parts.append(f"Participates in workflow(s): {', '.join(f'`{w}`' for w in cand['workflow_names'][:3])}.")
                for wn in cand["workflow_names"][:3]:
                    implemented_parts.append(f"Observed workflow `{wn}`")

            app_rep = " ".join(app_parts) or f"Referenced across `{project.name}` modules."
            proj_interp = (
                cand["docstrings"][0]
                if cand["docstrings"]
                else f"Within `{project.name}`, `{term}` is managed by {', '.join(cand['component_names'][:2]) or 'core modules'}."
            )
            unimplemented_parts = [
                "External real-world regulatory, manual, or third-party steps described in industry sources are NOT assumed to be implemented unless directly present in the repository."
            ]
            if m_info and not m_info.get("updated_by"):
                unimplemented_parts.append(f"No explicit update/transition writer was statically detected for `{m_info['name']}`—verify whether updates occur via external systems or migrations.")

            first_ref = cand["code_refs"][0] if cand["code_refs"] else {"file_path": "", "symbol": term, "start_line": 1}
            concept_to_code_chain = {
                "real_world_concept": term,
                "business_process": (industry_knowledge["real_world_workflow"] or industry_knowledge["real_world_definition"])[:180],
                "software_component": cand["component_names"][0] if cand["component_names"] else "Core Domain",
                "data_model": cand["model_names"][0] if cand["model_names"] else (first_ref.get("symbol") or "Not a standalone DB model"),
                "workflow": cand["workflow_names"][0] if cand["workflow_names"] else "Supporting module",
                "repository_implementation": (
                    f"{first_ref['file_path']}:L{first_ref.get('start_line', 1)}" if first_ref.get("file_path") else "See repository"
                ),
                "file_path": first_ref.get("file_path", ""),
            }

            # Layer 3: Engineering Interpretation (architectural implications grounded in code)
            eng_notes: list[str] = []
            if m_info and not m_info.get("created_by"):
                eng_notes.append(f"`{m_info['name']}` has no statically traced creator function—verify whether records are seeded, imported, or created dynamically.")
            if cand["workflow_names"]:
                eng_notes.append(f"Changes to `{term}`'s schema or invariants directly impact {', '.join(f'`{w}`' for w in cand['workflow_names'][:3])}; enforce validation and backward-compatible migrations.")
            if industry_id in ("finance", "healthcare", "insurance", "real_estate"):
                eng_notes.append(
                    f"In {industry_name}, `{term}` records typically require auditability, strict state-transition validation, and idempotent writes—verify these safeguards in the owning service."
                )
            engineering_interpretation = " ".join(eng_notes) or f"Keep `{term}`'s domain validation centralized inside its owning service boundary."

            assumptions: list[str] = []
            if not cand["docstrings"]:
                assumptions.append(f"No docstring business rule was found for `{term}` in code; verify company-specific edge cases with product/domain owners.")
            if industry_id == "ambiguous":
                assumptions.append("Industry vertical is ambiguous—confirm domain terminology before modifying behavior.")
            if not industry_knowledge["sources"]:
                assumptions.append("No external authoritative source was linked for this term yet.")

            # Persist ProjectDomainConcept row in PostgreSQL!
            row = existing_proj_rows.get(slug)
            kb_id = re_data["kb_entry_id"] if re_data else None
            ev_class = "researched_and_mapped" if re_data and re_data.get("sources") else ("ambiguous" if industry_id == "ambiguous" else "repo_only")
            if row is None:
                row = ProjectDomainConcept(
                    project_id=project.id,
                    domain_knowledge_entry_id=kb_id,
                    concept_name=term,
                    concept_slug=slug,
                    industry=industry_name,
                    subdomain=hyp.get("subdomain"),
                    project_interpretation=proj_interp,
                    application_representation=app_rep,
                    implemented_workflow_parts=implemented_parts,
                    unimplemented_industry_parts=unimplemented_parts,
                    engineering_interpretation=engineering_interpretation,
                    implementation_references=cand["code_refs"],
                    concept_to_code_chain=concept_to_code_chain,
                    ambiguity_note=ambiguity_note,
                    assumptions_to_confirm=assumptions,
                    evidence_classification=ev_class,
                )
                db.add(row)
            else:
                row.domain_knowledge_entry_id = kb_id
                row.industry = industry_name
                row.subdomain = hyp.get("subdomain")
                row.project_interpretation = proj_interp
                row.application_representation = app_rep
                row.implemented_workflow_parts = implemented_parts
                row.unimplemented_industry_parts = unimplemented_parts
                row.engineering_interpretation = engineering_interpretation
                row.implementation_references = cand["code_refs"]
                row.concept_to_code_chain = concept_to_code_chain
                row.ambiguity_note = ambiguity_note
                row.assumptions_to_confirm = assumptions
                row.evidence_classification = ev_class
                db.add(row)

            # Cross-validate researched real-world definition against THIS project's entities, fields, relationships & workflows!
            def_blob = f"{industry_knowledge['real_world_definition']} {industry_knowledge['real_world_workflow']} {' '.join(industry_knowledge['related_concepts'])}".lower()
            def_tokens = {w for w in re.findall(r"[a-z]{4,}", def_blob)}

            matched_fields: list[str] = []
            if m_info:
                for fld in (m_info.get("fields") or []):
                    fld_words = [w for w in re.split(r"[_\-]+", fld.lower()) if len(w) >= 4]
                    if any(w in def_tokens for w in fld_words) or fld.endswith("_id"):
                        matched_fields.append(fld)

            matched_relationships: list[str] = []
            model_names_set = {mn.lower() for mn in cand["model_names"]}
            if model_names_set:
                for rel in relationships:
                    if rel.relationship_type in ("references_model", "creates_record", "reads_record", "updates_record"):
                        if rel.source_name.lower() in model_names_set or rel.target_name.lower() in model_names_set:
                            edge_str = f"{rel.source_name} {rel.relationship_type.replace('_', ' ')} {rel.target_name}"
                            if edge_str not in matched_relationships and len(matched_relationships) < 5:
                                matched_relationships.append(edge_str)

            corroborating_signals: list[str] = []
            if m_info:
                corroborating_signals.append(f"persistent_model:{m_info['name']}")
            if matched_fields:
                corroborating_signals.append(f"aligned_fields:{','.join(matched_fields[:4])}")
            if matched_relationships:
                corroborating_signals.append(f"entity_relationships:{len(matched_relationships)}")
            if cand["workflow_names"]:
                corroborating_signals.append(f"workflows:{','.join(cand['workflow_names'][:2])}")
            if cand["docstrings"] or re.search(rf"\b{re.escape(term.lower())}\b", docs_text.lower()):
                corroborating_signals.append("docs_or_docstring_evidence")

            src_ranks = [int(s.get("authority_rank", 6)) for s in (industry_knowledge.get("sources") or []) if isinstance(s, dict)]
            best_rank = min(src_ranks) if src_ranks else 6
            has_auth_src = best_rank <= 4
            if industry_knowledge.get("sources"):
                corroborating_signals.append(f"external_source_tier_{best_rank}")

            alignment_score = round(min(1.0, len(corroborating_signals) / 5.0), 2)
            if len(corroborating_signals) >= 3 and industry_knowledge.get("sources"):
                val_status = "validated_against_code"
            elif len(corroborating_signals) >= 2:
                val_status = "partially_aligned"
            else:
                val_status = "unverified_hypothesis"

            domain_validation = {
                "project_alignment_score": alignment_score,
                "validation_status": val_status,
                "evidence_count": len(corroborating_signals),
                "corroborating_signals": corroborating_signals,
                "matched_fields": matched_fields[:6],
                "matched_relationships": matched_relationships[:5],
                "matched_workflows": cand["workflow_names"][:4],
                "best_authority_rank": best_rank,
                "has_authoritative_source": has_auth_src,
            }

            # Emit unified concept structure preserving backward-compatible top-level keys + explicit 3-layer sections!
            concepts_out.append(
                {
                    "term": term,
                    "slug": slug,
                    "domain": industry_name,
                    "domain_id": industry_id,
                    "subdomain": hyp.get("subdomain"),
                    "definition_source": industry_knowledge["evidence_classification"],
                    "domain_validation": domain_validation,
                    # Explicit 3-Layer Separation (Section 6)
                    "industry_knowledge": industry_knowledge,
                    "project_knowledge": {
                        "project_interpretation": proj_interp,
                        "application_representation": app_rep,
                        "implemented_workflow_parts": implemented_parts,
                        "unimplemented_industry_parts": unimplemented_parts,
                        "implementation_references": cand["code_refs"],
                        "concept_to_code_chain": concept_to_code_chain,
                    },
                    "engineering_interpretation": engineering_interpretation,
                    # Top-level convenience fields (clean compatibility with Glossary, Stage B & Tutor)
                    "real_world_meaning": industry_knowledge["real_world_definition"],
                    "why_it_exists": industry_knowledge["why_it_exists"],
                    "who_uses_it": industry_knowledge["who_uses_it"],
                    "business_operations": industry_knowledge["real_world_workflow"],
                    "practical_example": industry_knowledge["practical_explanation"],
                    "project_specific_meaning": proj_interp,
                    "application_representation": app_rep,
                    "related_concepts": industry_knowledge["related_concepts"],
                    "implementation_references": cand["code_refs"],
                    "concept_to_code_chain": concept_to_code_chain,
                    "sources": industry_knowledge["sources"],
                    "retrieved_at": industry_knowledge["retrieved_at"],
                    "cache_status": industry_knowledge["cache_status"],
                    "ambiguity_note": ambiguity_note,
                    "assumptions_to_confirm": assumptions,
                }
            )

        # Clean up stale project_domain_concepts no longer present
        for old_slug, old_row in existing_proj_rows.items():
            if old_slug not in active_slugs:
                db.delete(old_row)

        # Keep project GlossaryEntry rows in sync with freshly researched external domain concepts
        if concepts_out:
            existing_gloss = {
                g.slug: g
                for g in db.scalars(select(GlossaryEntry).where(GlossaryEntry.project_id == project.id)).all()
            }
            for c_out in concepts_out:
                g_slug = c_out["slug"]
                ik = c_out["industry_knowledge"]
                pk = c_out["project_knowledge"]
                g_row = existing_gloss.get(g_slug)
                if g_row is None:
                    db.add(
                        GlossaryEntry(
                            project_id=project.id,
                            term=c_out["term"],
                            slug=g_slug,
                            category="domain",
                            beginner_definition=ik["real_world_definition"],
                            technical_definition=pk["application_representation"],
                            practical_example=ik["practical_explanation"],
                            code_references=pk["implementation_references"][:4],
                            related_terms=ik["related_concepts"][:5],
                        )
                    )
                elif g_row.category == "domain":
                    g_row.term = c_out["term"]
                    g_row.beginner_definition = ik["real_world_definition"]
                    g_row.technical_definition = pk["application_representation"]
                    g_row.practical_example = ik["practical_explanation"]
                    g_row.code_references = pk["implementation_references"][:4]
                    g_row.related_terms = ik["related_concepts"][:5]
                    db.add(g_row)
            # Remove stale domain-category glossary entries that were filtered out as software plumbing
            for old_g_slug, old_g_row in existing_gloss.items():
                if old_g_row.category == "domain" and old_g_slug not in active_slugs:
                    db.delete(old_g_row)
        db.flush()

        # Enrich industry object with researched overview & sources
        ov = state.get("industry_overview") or {}
        industry_out = {
            **hyp,
            "domain_description": ov.get("summary") or hyp["domain_description"],
            "industry_workflow_summary": ov.get("real_world_workflow") or "",
            "industry_sources": ov.get("sources") or [],
        }

        return {
            "final_domain_intelligence": {
                "industry": industry_out,
                "industry_workflows": state.get("industry_workflows") or [],
                "concepts": concepts_out,
                "total_concepts": len(concepts_out),
                "research_metadata": state.get("research_stats") or {},
            }
        }

    graph = StateGraph(DomainResearchState)
    graph.add_node("phase_a_understand_project", phase_a_understand_project)
    graph.add_node("phase_b_autonomous_web_research", phase_b_autonomous_web_research)
    graph.add_node("phase_c_build_project_domain_model", phase_c_build_project_domain_model)

    graph.add_edge(START, "phase_a_understand_project")
    graph.add_edge("phase_a_understand_project", "phase_b_autonomous_web_research")
    graph.add_edge("phase_b_autonomous_web_research", "phase_c_build_project_domain_model")
    graph.add_edge("phase_c_build_project_domain_model", END)

    final_state: DomainResearchState = graph.compile().invoke({})
    return final_state["final_domain_intelligence"]
