"""Dedicated Business-Domain Classifier (Strictly Separated from Software/Tech Stack).

Classifies the EXTERNAL REAL-WORLD INDUSTRY / FIELD that a software product serves
(e.g., Real Estate, Banking & Finance, FinTech, Insurance, Healthcare, E-Commerce,
Logistics, Travel & Hospitality, Telecom, Manufacturing, Education, Legal, HR, Energy).

CRITICAL DESIGN RULE:
Software implementation technologies (LLMs, AI agents, pgvector, LangGraph, Kafka brokers,
Redis, Docker, FastAPI, React, RBAC, webhooks, ingestion jobs, chunks) MUST NEVER hijack
or pollute the business domain classification!

An AI-powered real estate platform using LLMs + pgvector + Kafka is in the **Real Estate**
business domain (so `Agent` = Real Estate Agent, `Broker` = Real Estate Broker,
`Developer` = Real Estate Developer, `Locality` = Real Estate Neighborhood/Locality).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models import CodeEntity, Project, User
from app.services.llm_gateway import call_llm_json


@dataclass(frozen=True)
class BusinessIndustrySpec:
    domain_id: str
    display_name: str
    search_phrase: str          # Clean 1–2 word real-world phrase for domain-scoped web search
    industry_noun: str          # Single core industry noun for disambiguation
    strong_business_signals: tuple[str, ...]
    supporting_business_signals: tuple[str, ...]
    # Optional domain-specific concept -> clean web search phrasing (ONLY for genuine polysemous nouns!)
    concept_search_hints: dict[str, str]


BUSINESS_INDUSTRY_TAXONOMY: dict[str, BusinessIndustrySpec] = {
    "real_estate": BusinessIndustrySpec(
        domain_id="real_estate",
        display_name="Real Estate & Property",
        search_phrase="real estate",
        industry_noun="real estate",
        strong_business_signals=(
            "real estate", "real_estate", "estate", "mls", "escrow", "realtor", "appraisal",
            "landlord", "property_listing", "property_type", "brokerage", "floor_plan", "floor plan",
            "floor plans", "brochure", "brochures", "bhk", "area_sqft", "carpet_area", "price_inr",
            "rera", "locality", "mortgage", "parcel", "township", "agency_name", "realtors",
        ),
        supporting_business_signals=(
            "property", "properties", "listing", "listings", "broker", "lease", "tenant",
            "showing", "closing", "commission", "buyer", "buyers", "seller", "sellers",
            "valuation", "apartment", "villa", "builder", "developer", "residential", "commercial",
        ),
        concept_search_hints={
            "agent": "real estate agent",
            "broker": "real estate broker",
            "developer": "real estate development",
            "project": "real estate development",
            "locality": "residential area",
            "property": "real property",
            "listing": "multiple listing service",
            "escrow": "escrow",
            "floor plan": "floor plan",
            "bhk": "apartment",
            "brochure": "brochure",
        },
    ),
    "finance": BusinessIndustrySpec(
        domain_id="finance",
        display_name="Banking & Financial Services",
        search_phrase="finance banking",
        industry_noun="finance",
        strong_business_signals=(
            "amortization", "repayment", "principal", "borrower", "lender", "ledger", "debt",
            "underwriting", "settlement", "interest_rate", "interest rate", "credit_score",
            "collateral", "disbursement", "delinquency", "loan_amount", "outstanding_balance",
            "kyc", "aml", "iban", "swift", "treasury", "fintech", "banking", "accounting",
        ),
        supporting_business_signals=(
            "loan", "interest", "equity", "credit", "debit", "portfolio", "invoice",
            "balance", "payment", "fx", "currency", "bank", "mortgage", "yield", "bond",
        ),
        concept_search_hints={
            "agent": "financial advisor broker",
            "broker": "stockbroker financial broker",
            "debt": "debt finance",
            "loan": "loan finance",
            "ledger": "general ledger accounting",
            "repayment": "loan repayment amortization",
            "account": "bank account financial",
            "equity": "equity finance",
            "portfolio": "portfolio finance",
        },
    ),
    "healthcare": BusinessIndustrySpec(
        domain_id="healthcare",
        display_name="Healthcare & Clinical Medicine",
        search_phrase="healthcare medical",
        industry_noun="healthcare",
        strong_business_signals=(
            "patient", "patients", "fhir", "hl7", "icd10", "diagnosis", "diagnoses",
            "prescription", "clinician", "ehr", "emr", "encounter", "medical", "hipaa",
            "npi", "cpt", "formulary", "triage", "clinical", "hospital",
        ),
        supporting_business_signals=(
            "physician", "doctor", "nurse", "referral", "ward", "appointment", "lab_result",
            "pharmacy", "symptom", "treatment", "telehealth", "clinic",
        ),
        concept_search_hints={
            "provider": "health care provider",
            "claim": "medical billing health insurance claim",
            "encounter": "patient medical encounter",
            "patient": "patient medicine",
            "diagnosis": "medical diagnosis",
            "prescription": "medical prescription",
        },
    ),
    "insurance": BusinessIndustrySpec(
        domain_id="insurance",
        display_name="Insurance & Risk Underwriting",
        search_phrase="insurance",
        industry_noun="insurance",
        strong_business_signals=(
            "policyholder", "deductible", "premium", "actuary", "adjuster", "endorsement",
            "insurtech", "insurance", "underwriter", "fnol", "reinsurance", "insured",
        ),
        supporting_business_signals=(
            "policy", "policies", "claim", "claims", "underwriting", "beneficiary",
            "coverage", "rider", "carrier", "liability", "loss",
        ),
        concept_search_hints={
            "agent": "insurance broker",
            "broker": "insurance broker",
            "policy": "insurance policy",
            "claim": "insurance claim",
            "underwriting": "underwriting insurance",
            "deductible": "deductible insurance",
            "premium": "insurance premium",
            "carrier": "insurance company",
        },
    ),
    "hospitality": BusinessIndustrySpec(
        domain_id="hospitality",
        display_name="Travel & Hospitality",
        search_phrase="hotel hospitality",
        industry_noun="hospitality",
        strong_business_signals=(
            "hotel", "hotels", "concierge", "folio", "occupancy", "check_in", "check-in",
            "itinerary", "hospitality", "guest", "guests", "resort", "room_number", "housekeeping",
        ),
        supporting_business_signals=(
            "reservation", "booking", "room", "rate_plan", "stay", "feedback", "review",
            "front_desk", "amenities", "traveler", "lodging",
        ),
        concept_search_hints={
            "guest": "hospitality",
            "hotel": "hotel",
            "reservation": "hotel reservation",
            "feedback": "customer satisfaction",
            "review": "customer review",
            "concierge": "concierge",
            "property": "hotel",
            "agent": "concierge",
        },
    ),
    "ecommerce": BusinessIndustrySpec(
        domain_id="ecommerce",
        display_name="E-Commerce & Retail",
        search_phrase="retail ecommerce",
        industry_noun="retail",
        strong_business_signals=(
            "sku", "storefront", "cart", "checkout", "merchandising", "fulfillment",
            "ecommerce", "e-commerce", "shopify", "shopping_cart", "line_item",
        ),
        supporting_business_signals=(
            "catalog", "order", "orders", "inventory", "merchant", "refund", "coupon",
            "promotion", "wishlist", "product", "products", "price", "retail",
        ),
        concept_search_hints={
            "sku": "stock keeping unit",
            "order": "purchase order retail",
            "inventory": "inventory retail",
            "fulfillment": "order fulfillment",
            "cart": "shopping cart software",
            "catalog": "product catalog retail",
        },
    ),
    "logistics": BusinessIndustrySpec(
        domain_id="logistics",
        display_name="Logistics & Supply Chain",
        search_phrase="logistics freight",
        industry_noun="logistics",
        strong_business_signals=(
            "waybill", "consignment", "freight", "customs", "manifest", "pallet",
            "shipment", "shipments", "supply_chain", "supply chain", "bill_of_lading",
        ),
        supporting_business_signals=(
            "carrier", "warehouse", "dispatch", "fleet", "tracking", "route",
            "parcel", "dock", "delivery", "cargo", "shipping",
        ),
        concept_search_hints={
            "carrier": "common carrier freight",
            "waybill": "waybill",
            "shipment": "freight transport",
            "warehouse": "warehouse logistics",
            "customs": "customs border freight",
        },
    ),
    "telecom": BusinessIndustrySpec(
        domain_id="telecom",
        display_name="Telecommunications",
        search_phrase="telecommunications",
        industry_noun="telecommunications",
        strong_business_signals=(
            "cdr", "sip", "pbx", "ivr", "roaming", "telephony", "telecom", "subscriber",
            "sim_card", "voip", "base_station",
        ),
        supporting_business_signals=("sim", "trunk", "bandwidth", "provisioning", "carrier", "sms"),
        concept_search_hints={
            "carrier": "telecommunications company",
            "subscriber": "telecommunications subscriber",
            "trunk": "trunking telecommunications",
        },
    ),
    "manufacturing": BusinessIndustrySpec(
        domain_id="manufacturing",
        display_name="Manufacturing & Industrial Operations",
        search_phrase="manufacturing industrial",
        industry_noun="manufacturing",
        strong_business_signals=(
            "bom", "work_order", "shop_floor", "bill_of_materials", "manufacturing",
            "assembly_line", "quality_control", "mes",
        ),
        supporting_business_signals=("assembly", "lot", "batch", "yield", "supplier", "plant", "machine", "maintenance", "scrap"),
        concept_search_hints={
            "bom": "bill of materials",
            "order": "work order manufacturing",
            "inventory": "manufacturing inventory",
        },
    ),
    "education": BusinessIndustrySpec(
        domain_id="education",
        display_name="Education & Learning",
        search_phrase="education",
        industry_noun="education",
        strong_business_signals=(
            "curriculum", "enrollment", "gradebook", "transcript", "rubric", "cohort",
            "student", "students", "learner", "syllabus", "pedagogy",
        ),
        supporting_business_signals=("course", "lesson", "assessment", "quiz", "instructor", "mastery", "school", "university"),
        concept_search_hints={
            "course": "course education",
            "curriculum": "curriculum",
            "enrollment": "school enrollment",
            "rubric": "rubric academic",
        },
    ),
}

# Tech/software plumbing tokens that MUST NEVER be used to determine a project's external business industry!
SOFTWARE_TECH_EXCLUSIONS = {
    "llm", "embedding", "embeddings", "pgvector", "langgraph", "langchain", "litellm",
    "pytorch", "tensorflow", "mlflow", "vector", "rag", "prompt", "prompts", "token",
    "tokens", "chunk", "chunks", "ingestion", "pipeline", "pipelines", "kafka", "redis",
    "celery", "rabbitmq", "docker", "kubernetes", "fastapi", "sqlalchemy", "alembic",
    "pydantic", "react", "nextjs", "typescript", "python", "postgres", "postgresql",
    "webhook", "webhooks", "rbac", "oauth", "jwt", "api_key", "outbox", "worker",
    "tesseract", "ocr", "pymupdf", "minio", "s3", "nginx", "vite", "tailwind",
}


def detect_geography(text: str) -> str | None:
    low = text.lower()
    for pattern, geo in [
        (r"\b(india|rbi|sebi|rera|gst|inr|price_inr|bhk|upi|lakhs?|crores?)\b", "India"),
        (r"\b(united states|u\.s\.|cfpb|sec\.gov|hipaa|finra|mls|usd)\b", "United States"),
        (r"\b(united kingdom|uk|fca|hmrc|gbp|nhs)\b", "United Kingdom"),
        (r"\b(european union|gdpr|sepa|eur|esma)\b", "European Union"),
    ]:
        if re.search(pattern, low):
            return geo
    return None


def classify_business_domain(
    *,
    db: Session,
    project: Project,
    user: User | None,
    entities: list[CodeEntity],
    domain_models: list[dict[str, Any]],
    docs_text: str,
    industry_override: str | None = None,
) -> dict[str, Any]:
    """Classify the EXTERNAL REAL-WORLD BUSINESS FIELD/INDUSTRY of a project.

    Strictly ignores software tech stack signals (LLMs, Kafka, pgvector, FastAPI, React, etc.)
    so an AI-powered real estate app is ALWAYS classified as Real Estate, never AI/Dev Platform!
    """
    # 0. Explicit override if provided by user
    if industry_override and industry_override in BUSINESS_INDUSTRY_TAXONOMY:
        spec = BUSINESS_INDUSTRY_TAXONOMY[industry_override]
        return {
            "primary_domain_id": spec.domain_id,
            "primary_domain": spec.display_name,
            "search_phrase": spec.search_phrase,
            "industry_noun": spec.industry_noun,
            "subdomain": None,
            "geography": detect_geography(docs_text),
            "domain_description": f"Explicitly classified in the {spec.display_name} industry.",
            "secondary_domains": [],
            "confidence": "high",
            "classifier_method": "user_override",
            "evidence_signals": [f"user_override:{industry_override}"],
            "ambiguity_note": None,
        }

    # 1. Build a CLEAN business-evidence corpus (weighting Project Name, README, Domain Models & Fields heavily!)
    high_weight_parts: list[str] = [
        project.name or "",
        project.description or "",
        docs_text or "",
    ]
    for m in domain_models:
        high_weight_parts.append(m["name"])
        if m.get("docstring"):
            high_weight_parts.append(m["docstring"])
        for fld in (m.get("fields") or []):
            high_weight_parts.append(str(fld))

    med_weight_parts: list[str] = []
    for e in entities[:250]:
        if e.entity_type in ("test", "config", "infrastructure"):
            continue
        med_weight_parts.append(e.name)
        meta = e.metadata_json or {}
        if meta.get("route_path"):
            med_weight_parts.append(str(meta["route_path"]))
        if e.docstring:
            med_weight_parts.append(e.docstring[:160])

    high_text = " ".join(high_weight_parts).lower()
    all_text = (high_text + " " + " ".join(med_weight_parts)).lower()
    geography = detect_geography(all_text)

    def _tokenize_business(text: str) -> set[str]:
        raw = set(re.findall(r"[a-z][a-z0-9_-]{1,32}", text))
        out: set[str] = set()
        for t in raw:
            if t in SOFTWARE_TECH_EXCLUSIONS:
                continue
            out.add(t)
            for sub in re.split(r"[_-]", t):
                if len(sub) >= 2 and sub not in SOFTWARE_TECH_EXCLUSIONS:
                    out.add(sub)
            if t.endswith("ies") and len(t) > 4:
                out.add(t[:-3] + "y")
            elif t.endswith("s") and len(t) > 3 and not t.endswith("ss"):
                out.add(t[:-1])
        return out

    high_tokens = _tokenize_business(high_text)
    all_tokens = _tokenize_business(all_text)

    # 2. Score ONLY external real-world business industries!
    scored: list[tuple[int, BusinessIndustrySpec, list[str]]] = []
    for spec in BUSINESS_INDUSTRY_TAXONOMY.values():
        score = 0
        matched: list[str] = []
        for kw in spec.strong_business_signals:
            in_high = (" " in kw and kw in high_text) or (kw in high_tokens)
            in_all = (" " in kw and kw in all_text) or (kw in all_tokens)
            if in_high:
                score += 6
                matched.append(kw)
            elif in_all:
                score += 4
                matched.append(kw)
        for kw in spec.supporting_business_signals:
            if kw in matched:
                continue
            in_high = (" " in kw and kw in high_text) or (kw in high_tokens)
            in_all = (" " in kw and kw in all_text) or (kw in all_tokens)
            if in_high:
                score += 2
                matched.append(kw)
            elif in_all:
                score += 1
                matched.append(kw)
        if score > 0:
            scored.append((score, spec, matched[:10]))

    scored.sort(key=lambda item: item[0], reverse=True)

    # 3. Optional LLM Business-Domain Classifier (strictly instructed to IGNORE tech stack!)
    llm_domain_id: str | None = None
    llm_subdomain: str | None = None
    llm_cls = call_llm_json(
        system_prompt=(
            "You are a Business Industry Classifier. Your ONLY job is to identify the EXTERNAL REAL-WORLD "
            "BUSINESS INDUSTRY / FIELD that this software serves (NOT its software stack!).\n"
            "CRITICAL RULE: Ignore ALL software technologies (LLMs, AI agents, pgvector, Kafka, Redis, FastAPI, React, Docker, RAG).\n"
            "Examples:\n"
            "- An AI app that extracts property brochures for agents & buyers -> 'real_estate' (NOT AI/software!)\n"
            "- An AI voice calling app that collects hotel guest feedback -> 'hospitality' (NOT AI/software!)\n"
            "- A Kafka-based loan servicing system -> 'finance' (NOT streaming/software!)\n"
            f"Valid domain_id values: {list(BUSINESS_INDUSTRY_TAXONOMY.keys()) + ['developer_tools', 'ambiguous']}.\n"
            "Return JSON: {\"domain_id\": \"...\", \"subdomain\": \"short phrase\", \"confidence\": \"high|medium|ambiguous\", \"reasoning\": \"1 sentence\"}."
        ),
        user_prompt=(
            f"Project Name: {project.name}\n"
            f"Description: {project.description or ''}\n"
            f"README Excerpt: {docs_text[:1200]}\n"
            f"Domain Models & Fields: {[(m['name'], (m.get('fields') or [])[:6]) for m in domain_models[:10]]}"
        ),
        workflow_name="business_domain_classifier",
        user=user,
        project_id=project.id,
        db=db,
        max_tokens=250,
    )
    if llm_cls and isinstance(llm_cls, dict):
        cand_id = str(llm_cls.get("domain_id") or "").strip().lower()
        if cand_id in BUSINESS_INDUSTRY_TAXONOMY:
            llm_domain_id = cand_id
            llm_subdomain = str(llm_cls.get("subdomain") or "")[:120] or None

    # 4. Combine LLM + deterministic business-evidence scoring
    if llm_domain_id and (not scored or scored[0][1].domain_id == llm_domain_id or scored[0][0] < 10):
        spec = BUSINESS_INDUSTRY_TAXONOMY[llm_domain_id]
        matched_sigs = next((m for _, sp, m in scored if sp.domain_id == llm_domain_id), [])
        return {
            "primary_domain_id": spec.domain_id,
            "primary_domain": spec.display_name,
            "search_phrase": spec.search_phrase,
            "industry_noun": spec.industry_noun,
            "subdomain": llm_subdomain or (", ".join(matched_sigs[:3]) or None),
            "geography": geography,
            "domain_description": f"Classified in the {spec.display_name} field based on product purpose and business entities.",
            "secondary_domains": [
                {"domain_id": sp.domain_id, "display_name": sp.display_name, "evidence": m[:5]}
                for sc, sp, m in scored[:3]
                if sp.domain_id != spec.domain_id and sc >= 5
            ],
            "confidence": "high" if matched_sigs else "medium",
            "classifier_method": "llm_and_business_evidence",
            "evidence_signals": matched_sigs,
            "ambiguity_note": None,
        }

    if not scored or scored[0][0] < 4:
        return {
            "primary_domain_id": "ambiguous",
            "primary_domain": "Unspecified / General Business Domain",
            "search_phrase": "",
            "industry_noun": "",
            "subdomain": None,
            "geography": geography,
            "domain_description": "No specific external business industry (e.g., Real Estate, Banking, Healthcare, Hospitality) dominated the repository evidence.",
            "secondary_domains": [],
            "confidence": "ambiguous",
            "classifier_method": "business_evidence_classifier",
            "evidence_signals": scored[0][2] if scored else [],
            "ambiguity_note": (
                "Available repository docs and business models do not conclusively identify a specific external industry vertical. "
                "CodeSage will not guess or confuse software technologies with a business domain—confirm the industry with stakeholders."
            ),
        }

    top_score, top_spec, top_matched = scored[0]
    secondaries = [
        {"domain_id": sp.domain_id, "display_name": sp.display_name, "evidence": m[:5]}
        for sc, sp, m in scored[1:3]
        if sc >= 5 and sc >= top_score * 0.45
    ]
    confidence = "high" if top_score >= 8 else "medium"
    amb_note = None
    if secondaries and scored[1][0] >= top_score * 0.85:
        amb_note = f"Strong business evidence appeared for both **{top_spec.display_name}** and **{secondaries[0]['display_name']}**."

    return {
        "primary_domain_id": top_spec.domain_id,
        "primary_domain": top_spec.display_name,
        "search_phrase": top_spec.search_phrase,
        "industry_noun": top_spec.industry_noun,
        "subdomain": ", ".join(top_matched[:3]) or None,
        "geography": geography,
        "domain_description": f"External business industry classified as **{top_spec.display_name}** from verified product & entity evidence ({', '.join(top_matched[:5])}).",
        "secondary_domains": secondaries,
        "confidence": confidence,
        "classifier_method": "business_evidence_classifier",
        "evidence_signals": top_matched,
        "ambiguity_note": amb_note,
    }


def build_domain_search_queries(term: str, domain_id: str, search_phrase: str, industry_noun: str) -> list[str]:
    """Build ordered, domain-first external search queries for a business concept.

    Guarantees that in Real Estate, 'Agent' searches 'real estate agent' and 'Broker' searches
    'real estate broker' (never AI agent or Kafka broker!).
    """
    term_low = term.strip().lower()
    queries: list[str] = []
    spec = BUSINESS_INDUSTRY_TAXONOMY.get(domain_id)
    if spec and term_low in spec.concept_search_hints:
        queries.append(spec.concept_search_hints[term_low])

    if search_phrase and search_phrase.lower() not in term_low:
        queries.append(f"{search_phrase} {term}")
    if industry_noun and industry_noun.lower() not in term_low:
        q2 = f"{term} {industry_noun}"
        if q2 not in queries:
            queries.append(q2)
    if not queries:
        queries.append(term)
    return queries
