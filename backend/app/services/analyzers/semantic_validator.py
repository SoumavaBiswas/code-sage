"""Multi-Evidence Semantic Validation Engine.

Audits the Stage A System Knowledge Model across four critical accuracy dimensions,
requiring multi-source corroboration before marking claims as verified:

1. Business Terminology Validation:
   Corroborates each domain concept across model definitions, fields, FK relationships,
   workflows, docs/docstrings, and external sources.
2. Deployment & Service Boundary Validation:
   Verifies that every deployed service, background worker, in-process module, internal
   component, infrastructure container, and external system has explicit boundary evidence
   (never letting an in-process Python/TS module masquerade as an independently deployed service).
3. Design Pattern Multi-Evidence Validation:
   Requires >= 2 concrete structural signals (files, symbols, behavioral relationships) before
   allowing `confidence == "verified"`; downgrades weak 1-signal matches to `inferred_single_signal`.
4. Architectural & Workflow Relationship Validation:
   Separates runtime-config verified links (Compose/K8s/Nginx), verified AST static links,
   and statically inferred links, and reports workflow error-path & sync/async coverage.
"""

from __future__ import annotations

from typing import Any


def validate_system_semantics(
    *,
    domain_intelligence: dict[str, Any],
    service_map: dict[str, Any],
    design_patterns: list[dict[str, Any]],
    workflows: list[dict[str, Any]],
    infra: dict[str, Any],
) -> dict[str, Any]:
    """Audit and calibrate semantic claims across the System Knowledge Model."""
    warnings: list[str] = []

    # ------------------------------------------------------------------
    # 1. Business Terminology Multi-Evidence Audit
    # ------------------------------------------------------------------
    concepts = domain_intelligence.get("concepts") or []
    validated_terms = 0
    partial_terms = 0
    unverified_terms = 0
    authoritative_source_terms = 0

    for c in concepts:
        dv = c.get("domain_validation") or {}
        ev_cnt = int(dv.get("evidence_count", 0))
        status = dv.get("validation_status")
        if status == "validated_against_code" or ev_cnt >= 3:
            validated_terms += 1
        elif status == "partially_aligned" or ev_cnt == 2:
            partial_terms += 1
        else:
            unverified_terms += 1
        if dv.get("has_authoritative_source"):
            authoritative_source_terms += 1

    if unverified_terms > 0:
        warnings.append(
            f"{unverified_terms} domain term(s) have single-source or uncorroborated evidence and should be verified with domain stakeholders."
        )

    # ------------------------------------------------------------------
    # 2. Deployment & Service Boundary Validation
    # ------------------------------------------------------------------
    scg = service_map.get("service_communication_graph") or {}
    scg_nodes = scg.get("nodes") or []
    boundaries = scg.get("deployment_boundaries") or {}
    has_runtime_manifest = bool(infra.get("compose_services") or infra.get("k8s_deployments"))

    boundary_counts = {
        "deployed_service": 0,
        "background_worker": 0,
        "application_module": 0,
        "internal_component": 0,
        "infrastructure_service": 0,
        "external_system": 0,
    }
    boundary_corroborated = 0
    boundary_inferred = 0

    for n in scg_nodes:
        bcat = str(n.get("boundary_category") or "application_module")
        if bcat in boundary_counts:
            boundary_counts[bcat] += 1
        ev = str(n.get("deployment_evidence") or "")
        if bcat in ("deployed_service", "background_worker", "infrastructure_service") and (
            "docker-compose" in ev.lower() or "kubernetes" in ev.lower() or "independent repository" in ev.lower()
        ):
            boundary_corroborated += 1
            n["boundary_confidence"] = "verified_runtime_manifest"
        elif bcat in ("application_module", "internal_component") and n.get("parent_deployed_service"):
            boundary_corroborated += 1
            n["boundary_confidence"] = "verified_static_in_process"
        elif bcat == "external_system" and (n.get("called_by") or []):
            boundary_corroborated += 1
            n["boundary_confidence"] = "verified_static_integration"
        else:
            boundary_inferred += 1
            n["boundary_confidence"] = "inferred_static"

    if not has_runtime_manifest and (boundary_counts["deployed_service"] + boundary_counts["background_worker"]) > 1:
        warnings.append(
            "Multiple deployment boundaries were inferred without Compose/Kubernetes manifests—confirm runtime topology."
        )

    # ------------------------------------------------------------------
    # 3. Design Pattern Multi-Evidence Calibration (in-place confidence calibration!)
    # ------------------------------------------------------------------
    patterns_multi_verified = 0
    patterns_downgraded = 0

    for pat in design_patterns:
        impl_files = pat.get("implementation_files") or []
        impl_syms = pat.get("implementation_symbols") or []
        signals: list[str] = []
        if len(impl_files) >= 1:
            signals.append(f"files:{len(impl_files)}")
        if len(impl_files) >= 2:
            signals.append("multi_file_consistency")
        if len(impl_syms) >= 2:
            signals.append(f"symbols:{len(impl_syms)}")
        if pat.get("interaction") and len(str(pat["interaction"])) >= 30:
            signals.append("behavioral_interaction")

        pat["evidence_count"] = len(signals)
        pat["corroborating_signals"] = signals

        if len(signals) >= 2 and (len(impl_files) >= 2 or len(impl_syms) >= 2):
            pat["confidence"] = "verified"
            pat["validation_status"] = "multi_evidence_verified"
            patterns_multi_verified += 1
        else:
            pat["confidence"] = "inferred_single_signal"
            pat["validation_status"] = "single_signal_inferred"
            pat["validation_note"] = (
                "Supported by only one file or symbol signal—treat as a tentative pattern match until corroborated."
            )
            patterns_downgraded += 1

    # ------------------------------------------------------------------
    # 4. Architectural & Workflow Relationship Validation
    # ------------------------------------------------------------------
    svc_edges = service_map.get("edges") or []
    runtime_verified_edges = sum(
        1
        for e in svc_edges
        if e.get("confidence_status") == "verified"
        and any(k in str(e.get("mechanism", "")).lower() for k in ("docker-compose", "proxy_pass", "k8s", "kubernetes"))
    )
    static_verified_edges = sum(
        1 for e in (scg.get("edges") or []) if e.get("verified")
    )
    static_inferred_edges = sum(
        1 for e in (scg.get("edges") or []) if not e.get("verified")
    ) + sum(1 for e in svc_edges if e.get("confidence_status") != "verified")

    wf_verified_steps = 0
    wf_inferred_steps = 0
    wf_with_error_paths = 0
    wf_with_async_or_db = 0
    for wf in workflows:
        es = wf.get("evidence_summary") or {}
        wf_verified_steps += int(es.get("verified_static_steps", 0))
        wf_inferred_steps += int(es.get("inferred_static_steps", 0))
        if es.get("has_error_paths") or wf.get("error_paths"):
            wf_with_error_paths += 1
        if es.get("has_async_boundary") or es.get("has_persistence"):
            wf_with_async_or_db += 1

    # Aggregate evidence quality score (0.0 - 1.0)
    total_checks = max(
        1,
        len(concepts) + len(scg_nodes) + len(design_patterns) + wf_verified_steps + wf_inferred_steps,
    )
    verified_total = validated_terms + partial_terms + boundary_corroborated + patterns_multi_verified + wf_verified_steps
    overall_score = round(min(1.0, verified_total / total_checks), 2)

    return {
        "overall_evidence_score": overall_score,
        "business_terminology": {
            "total_concepts": len(concepts),
            "validated_against_code": validated_terms,
            "partially_aligned": partial_terms,
            "unverified_hypothesis": unverified_terms,
            "with_authoritative_tier_1_4_source": authoritative_source_terms,
        },
        "deployment_boundaries": {
            "evidence_source": boundaries.get("evidence_source", "static_analysis"),
            "category_counts": boundary_counts,
            "corroborated_nodes": boundary_corroborated,
            "inferred_nodes": boundary_inferred,
        },
        "design_patterns": {
            "total_detected": len(design_patterns),
            "multi_evidence_verified": patterns_multi_verified,
            "single_signal_downgraded": patterns_downgraded,
        },
        "architectural_relationships": {
            "verified_runtime_config_edges": runtime_verified_edges,
            "verified_static_ast_edges": static_verified_edges,
            "inferred_static_edges": static_inferred_edges,
        },
        "workflows": {
            "total_workflows": len(workflows),
            "verified_static_steps": wf_verified_steps,
            "inferred_static_steps": wf_inferred_steps,
            "workflows_with_error_paths": wf_with_error_paths,
            "workflows_with_persistence_or_async": wf_with_async_or_db,
        },
        "warnings": warnings,
    }
