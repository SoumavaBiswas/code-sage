"""Scalable Multi-Repository & Organizational Ecosystem Topology Analyzer.

Scales seamlessly from a single repository to organizations with dozens or hundreds
of interconnected repositories by:
1. Classifying repositories into architectural tiers (Edge/Frontend, Domain Services,
   Async/Data Pipelines, Shared Libraries, Infrastructure/Platform).
2. Computing fan-in / fan-out metrics to identify high-impact shared libraries and
   central hub services.
3. Validating cross-service edges (distinguishing verified contracts/configs from inferred links).
4. Emitting a clean, bounded/clustered Mermaid diagram that remains readable even at
   100+ repositories (grouping by tier when node count > 18).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from app.models import CodeEntity, CodeRelationship, Repository
from app.services.analyzers.archetypes import DATA_ML_FRAMEWORKS, FRONTEND_FRAMEWORKS, MESSAGING_FRAMEWORKS


def _classify_repo_tier(repo: Repository, repo_entities: list[CodeEntity], fan_in: int, fan_out: int) -> str:
    fws = set(repo.frameworks or [])
    name_low = repo.name.lower()
    has_eps = any(e.entity_type == "endpoint" for e in repo_entities)
    has_ui = bool(fws & FRONTEND_FRAMEWORKS) or any(e.entity_type in ("ui_page", "ui_component") for e in repo_entities)
    has_data = bool(fws & DATA_ML_FRAMEWORKS) or any(e.entity_type in ("pipeline", "ml_model") for e in repo_entities)
    has_events = bool(fws & MESSAGING_FRAMEWORKS) or any(e.entity_type in ("worker", "event_consumer") for e in repo_entities)

    if any(k in name_low for k in ("shared", "common", "sdk", "lib", "kit", "contracts", "proto", "types")) or (fan_in >= 2 and not has_eps and not has_ui):
        return "Shared Libraries & Contracts"
    if any(k in name_low for k in ("infra", "terraform", "deploy", "k8s", "helm", "platform", "ops")) or (fws <= {"Docker", "Kubernetes", "Terraform"} and bool(fws)):
        return "Infrastructure & Platform"
    if has_ui and not has_eps:
        return "Edge & Frontend Applications"
    if has_data and not has_eps:
        return "Data & ML Platforms"
    if has_events and not has_eps:
        return "Async Workers & Event Consumers"
    return "Domain & API Services"


def build_organization_topology(
    repos: list[Repository],
    entities: list[CodeEntity],
    relationships: list[CodeRelationship],
) -> dict[str, Any]:
    """Build scalable tier-grouped organizational architecture metadata (1 to N repos)."""
    if len(repos) <= 1:
        return {
            "is_multi_repo": False,
            "repository_count": len(repos),
            "tiers": [],
            "shared_libraries": [],
            "hub_services": [],
            "clustered_mermaid": None,
        }

    ents_by_repo: dict[str, list[CodeEntity]] = defaultdict(list)
    for e in entities:
        ents_by_repo[e.repository_id].append(e)

    fan_in: Counter[str] = Counter()
    fan_out: Counter[str] = Counter()
    cross_edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for rel in relationships:
        if rel.relationship_type in ("repo_depends_on", "service_communicates"):
            key = (rel.source_name, rel.target_name, rel.relationship_type)
            if key not in seen_edges and rel.source_name != rel.target_name:
                seen_edges.add(key)
                fan_out[rel.source_name] += 1
                fan_in[rel.target_name] += 1
                cross_edges.append(
                    {
                        "source": rel.source_name,
                        "target": rel.target_name,
                        "mechanism": rel.relationship_type.replace("_", " "),
                        "status": "inferred" if rel.is_inferred else "verified",
                        "evidence": rel.evidence_snippet or "",
                    }
                )

    tiers_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    shared_libs: list[dict[str, Any]] = []
    hub_services: list[dict[str, Any]] = []

    for r in repos:
        tier = _classify_repo_tier(r, ents_by_repo.get(r.id, []), fan_in[r.name], fan_out[r.name])
        item = {
            "name": r.name,
            "primary_language": r.primary_language or "unknown",
            "frameworks": (r.frameworks or [])[:5],
            "file_count": r.file_count,
            "fan_in": fan_in[r.name],
            "fan_out": fan_out[r.name],
            "tier": tier,
        }
        tiers_map[tier].append(item)
        if tier == "Shared Libraries & Contracts" or fan_in[r.name] >= 2:
            shared_libs.append(item)
        if fan_in[r.name] + fan_out[r.name] >= 2:
            hub_services.append(item)

    tiers_list = [
        {"tier": tier_name, "count": len(items), "repositories": sorted(items, key=lambda x: x["fan_in"] + x["fan_out"], reverse=True)}
        for tier_name, items in sorted(tiers_map.items(), key=lambda kv: len(kv[1]), reverse=True)
    ]

    # Build scalable Mermaid: individual nodes up to 18 repos, tier-clustered summary for 19..500+ repos
    def _sid(raw: str) -> str:
        return re.sub(r"[^A-Za-z0-9_]", "_", raw)[:28] or "R"

    lines = ["flowchart LR"]
    if len(repos) <= 18:
        for t in tiers_list:
            sub_id = _sid(t["tier"])
            lines.append(f'    subgraph {sub_id}["{t["tier"]}"]')
            for r in t["repositories"]:
                lbl = re.sub(r'["\[\]()]', "", r["name"])[:28]
                lines.append(f'        {_sid(r["name"])}["{lbl}"]')
            lines.append("    end")
        for ce in cross_edges[:30]:
            arrow = "-->" if ce["status"] == "verified" else "-.->"
            mlbl = re.sub(r'["|\n]', " ", ce["mechanism"])[:22]
            lines.append(f"    {_sid(ce['source'])} {arrow}|{mlbl}| {_sid(ce['target'])}")
    else:
        # Scalable tier-level topology for large orgs (50–500+ repos)
        repo_to_tier = {r["name"]: t["tier"] for t in tiers_list for r in t["repositories"]}
        for t in tiers_list:
            lbl = f"{t['tier']} ({t['count']} repos)"
            lines.append(f'    {_sid(t["tier"])}["{lbl}"]')
        tier_edges: Counter[tuple[str, str]] = Counter()
        for ce in cross_edges:
            st = repo_to_tier.get(ce["source"])
            tt = repo_to_tier.get(ce["target"])
            if st and tt and st != tt:
                tier_edges[(st, tt)] += 1
        for (st, tt), cnt in tier_edges.most_common(20):
            lines.append(f"    {_sid(st)} -->|{cnt} link(s)| {_sid(tt)}")

    return {
        "is_multi_repo": True,
        "repository_count": len(repos),
        "tiers": tiers_list,
        "shared_libraries": sorted(shared_libs, key=lambda x: x["fan_in"], reverse=True)[:10],
        "hub_services": sorted(hub_services, key=lambda x: x["fan_in"] + x["fan_out"], reverse=True)[:10],
        "cross_repo_edges": cross_edges[:50],
        "clustered_mermaid": "\n".join(lines) if len(lines) > 1 else None,
    }
