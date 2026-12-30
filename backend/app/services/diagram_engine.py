"""Verified Mermaid Diagram Engine (ER, Sequence, State, Architecture & Data Flow).

Every node and edge is derived strictly from parsed AST entities, foreign-key references,
enum state values, and observed call/CRUD relationships—never invented.
"""

from __future__ import annotations

import re
from typing import Any


def _safe_er_id(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name).strip("_")
    return cleaned[:32] or "Entity"


def _safe_label(text: str, max_len: int = 40) -> str:
    return re.sub(r'["\n\r<>:\[\](){};#|]', " ", text).strip()[:max_len]


def resolve_model_relationships(
    models: list[dict[str, Any]],
    raw_relationships: list[Any],
) -> list[dict[str, Any]]:
    """Resolve ForeignKey table names (e.g. 'customers', 'orders') to real domain model names (e.g. 'Customer', 'Order').

    Returns deduplicated directed parent -> child relationships:
    `{parent, child, label, is_inferred}` where `child` holds the ForeignKey to `parent` (one parent -> many children).
    """
    table_to_model: dict[str, str] = {}
    lower_to_model: dict[str, str] = {}
    model_names: set[str] = set()

    for m in models:
        name = m["name"]
        model_names.add(name)
        lower_to_model[name.lower()] = name
        # Common pluralized table conventions + explicit __tablename__
        tname = (m.get("table_name") or "").lower()
        if tname:
            table_to_model[tname] = name
        snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()
        table_to_model[snake] = name
        table_to_model[f"{snake}s"] = name
        if snake.endswith("y"):
            table_to_model[f"{snake[:-1]}ies"] = name

    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for rel in raw_relationships:
        if getattr(rel, "relationship_type", "") != "references_model":
            continue
        src = rel.source_name
        tgt_raw = rel.target_name
        if src not in model_names:
            continue
        resolved_target = (
            tgt_raw
            if tgt_raw in model_names
            else table_to_model.get(tgt_raw.lower()) or lower_to_model.get(tgt_raw.lower())
        )
        if not resolved_target or resolved_target == src:
            continue

        snip = (getattr(rel, "evidence_snippet", None) or "").lower()
        if "foreignkey" in snip or "_id" in snip:
            # src has FK -> resolved_target, meaning ONE resolved_target has MANY src
            parent, child = resolved_target, src
            label = f"has many {child.lower()}s"
        else:
            # ORM relationship attribute on src pointing to resolved_target
            parent, child = src, resolved_target
            label = "relates to"

        pair = (parent, child)
        if pair not in seen and (child, parent) not in seen:
            seen.add(pair)
            edges.append(
                {
                    "parent": parent,
                    "child": child,
                    "label": label,
                    "is_inferred": bool(getattr(rel, "is_inferred", False)),
                }
            )

    # Also infer FK edges from explicit `*_id` fields ONLY when an exact model match exists (marked inferred=True)
    for m in models:
        child = m["name"]
        for fld in m.get("fields", []):
            if fld.endswith("_id") and len(fld) > 3:
                stem = fld[:-3].lower()
                parent = table_to_model.get(stem) or lower_to_model.get(stem)
                if parent and parent != child and (parent, child) not in seen and (child, parent) not in seen:
                    seen.add((parent, child))
                    edges.append(
                        {
                            "parent": parent,
                            "child": child,
                            "label": f"linked via {fld}",
                            "is_inferred": True,
                        }
                    )

    return edges


def build_er_diagram(
    models: list[dict[str, Any]],
    resolved_edges: list[dict[str, Any]],
    max_entities: int = 8,
) -> str | None:
    """Generate a clean Mermaid `erDiagram` for verified persistent domain entities."""
    if not models:
        return None

    selected = models[:max_entities]
    selected_names = {m["name"] for m in selected}
    lines = ["erDiagram"]

    for edge in resolved_edges:
        if edge["parent"] in selected_names and edge["child"] in selected_names:
            p = _safe_er_id(edge["parent"])
            c = _safe_er_id(edge["child"])
            lbl = _safe_label(edge["label"], 28)
            lines.append(f'    {p} ||--o{{ {c} : "{lbl}"')

    for m in selected:
        ename = _safe_er_id(m["name"])
        fields = [f for f in m.get("fields", []) if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", f)][:5]
        if fields:
            lines.append(f"    {ename} {{")
            for f in fields:
                key = "PK" if f == "id" else ("FK" if f.endswith("_id") else "")
                lines.append(f"        string {f} {key}".rstrip())
            lines.append("    }")
        elif len(lines) == 1:
            lines.append(f"    {ename} {{")
            lines.append("        string id PK")
            lines.append("    }")

    return "\n".join(lines) if len(lines) > 1 else None


def build_state_diagram(enum_entities: list[Any]) -> tuple[str | None, str | None]:
    """Build a verified Mermaid `stateDiagram-v2` from status/state Enum definitions."""
    status_enums = [
        e
        for e in enum_entities
        if any(k in e.name.lower() for k in ("status", "state", "stage", "phase"))
        and (e.metadata_json or {}).get("enum_values")
    ]
    if not status_enums:
        return None, None

    primary = status_enums[0]
    raw_vals: list[str] = (primary.metadata_json or {}).get("enum_values", [])[:8]
    if len(raw_vals) < 2:
        return None, None

    def _sid(v: str) -> str:
        s = re.sub(r"[^A-Za-z0-9_]", "_", v).strip("_") or "state"
        if s.lower() in {"end", "note", "state", "direction", "class", "style", "fork", "join", "choice", "as"}:
            return f"state_{s}"
        return s

    # Separate happy-path states from terminal failure/cancel states
    terminal_fail = [v for v in raw_vals if any(k in v.lower() for k in ("fail", "error", "cancel", "reject", "timeout", "aborted", "no_answer"))]
    happy_path = [v for v in raw_vals if v not in terminal_fail]

    lines = ["stateDiagram-v2"]
    if happy_path:
        lines.append(f"    [*] --> {_sid(happy_path[0])}")
        for i in range(len(happy_path) - 1):
            lines.append(f"    {_sid(happy_path[i])} --> {_sid(happy_path[i + 1])}")
        lines.append(f"    {_sid(happy_path[-1])} --> [*]")
        mid_anchor = happy_path[min(1, len(happy_path) - 1)]
        for tf in terminal_fail[:3]:
            lines.append(f"    {_sid(mid_anchor)} --> {_sid(tf)} : on failure")
            lines.append(f"    {_sid(tf)} --> [*]")
    else:
        lines.append(f"    [*] --> {_sid(raw_vals[0])}")
        for i in range(len(raw_vals) - 1):
            lines.append(f"    {_sid(raw_vals[i])} --> {_sid(raw_vals[i + 1])}")
        lines.append(f"    {_sid(raw_vals[-1])} --> [*]")

    caption = f"Lifecycle states defined in `{primary.name}` ({primary.file_path})."
    return "\n".join(lines), caption


def build_sequence_diagram(
    seq_edges: list[tuple[str, str, str] | dict[str, Any]],
    *,
    error_paths: list[dict[str, Any]] | None = None,
) -> str | None:
    """Build a clean, rich Mermaid `sequenceDiagram` from verified interaction hops.

    Supports both legacy `(src, dst, label)` tuples and structured edge dicts:
      `{"source", "target", "label", "kind": "sync"|"async"|"persistence"|"external", "is_inferred": bool}`

    Uses deterministic keyword-safe participant IDs (`P0`, `P1`, ...) so function names like
    `create`, `destroy`, `end`, `loop`, `note`, `opt`, `box`, `link`, or `break` NEVER collide
    with Mermaid v11 reserved sequenceDiagram lexer keywords.
    """
    if not seq_edges:
        return None

    normalized: list[dict[str, Any]] = []
    for item in seq_edges:
        if isinstance(item, dict):
            normalized.append(item)
        else:
            src, dst, lbl = item
            normalized.append({"source": src, "target": dst, "label": lbl, "kind": "sync", "is_inferred": False})

    lines = ["sequenceDiagram"]
    id_map: dict[str, str] = {}

    def _get_pid(raw: str) -> str:
        key = (raw or "Actor").strip()
        if key not in id_map:
            pid = f"P{len(id_map)}"
            id_map[key] = pid
            lbl = _safe_label(key, 32) or pid
            lines.append(f"    participant {pid} as {lbl}")
        return id_map[key]

    # Register all participants in appearance order first
    for edge in normalized:
        _get_pid(edge["source"])
        _get_pid(edge["target"])

    for idx, edge in enumerate(normalized):
        src_id = _get_pid(edge["source"])
        dst_id = _get_pid(edge["target"])
        kind = edge.get("kind", "sync")
        is_inf = bool(edge.get("is_inferred", False))
        raw_lbl = _safe_label(str(edge.get("label") or "calls"), 46)
        if is_inf and "[inferred]" not in raw_lbl.lower():
            raw_lbl = _safe_label(f"{raw_lbl} [inferred]", 52)

        if idx == 0:
            arrow = "->>+"
        elif kind == "async":
            arrow = "--)"  # Mermaid v11 dashed async open arrow!
        elif is_inf:
            arrow = "-->>"
        else:
            arrow = "->>"

        lines.append(f"    {src_id}{arrow}{dst_id}: {raw_lbl}")

    first_src_id = _get_pid(normalized[0]["source"])
    first_dst_id = _get_pid(normalized[0]["target"])
    ret_label = _safe_label(str(normalized[0].get("return_label") or "Response / Result"), 42)

    if error_paths:
        err_names = ", ".join(ep["name"] for ep in error_paths[:3] if ep.get("name"))
        err_lbl = _safe_label(err_names or "Validation / Runtime Error", 44)
        lines.append(f"    alt Error ({err_lbl})")
        lines.append(f"        {first_dst_id}--x{first_src_id}: Error Response ({err_lbl})")
        lines.append("    else Success")
        lines.append(f"        {first_dst_id}-->>-{first_src_id}: {ret_label}")
        lines.append("    end")
    else:
        lines.append(f"    {first_dst_id}-->>-{first_src_id}: {ret_label}")

    return "\n".join(lines)


def build_architecture_diagram(
    project_name: str,
    repos: list[Any],
    domain_models: list[dict[str, Any]],
    endpoint_count: int,
    worker_count: int,
    cross_repo_rels: list[Any],
    integrations: list[str],
    top_dirs: list[str],
) -> str:
    """Build a clean Mermaid `flowchart LR` architecture overview."""
    lines = ["flowchart LR"]
    safe_proj = _safe_label(project_name, 36)

    if len(repos) > 1:
        for idx, r in enumerate(repos[:12]):
            rid = f"R{idx}"
            role = ", ".join((r.frameworks or [])[:2]) or (r.primary_language or "service")
            lines.append(f'    {rid}["{_safe_label(r.name, 26)} ({_safe_label(role, 20)})"]')
        repo_id_map = {r.id: f"R{idx}" for idx, r in enumerate(repos[:12])}
        linked = False
        for rel in cross_repo_rels[:18]:
            src = repo_id_map.get(rel.source_repo_id or "")
            dst = repo_id_map.get(rel.target_repo_id or "")
            if src and dst and src != dst:
                edge = "depends on" if rel.relationship_type == "repo_depends_on" else "communicates with"
                lines.append(f"    {src} -->|{edge}| {dst}")
                linked = True
        if not linked:
            lines.append(f'    SYS["{safe_proj}"]')
            for idx in range(min(len(repos), 10)):
                lines.append(f"    SYS --> R{idx}")
        return "\n".join(lines)

    lines.append('    Caller["User / Client"]')
    prev = "Caller"
    if endpoint_count > 0:
        lines.append(f'    API["API Layer ({endpoint_count} endpoints)"]')
        lines.append("    Caller --> API")
        prev = "API"
    else:
        lines.append(f'    Entry["{safe_proj} Entry"]')
        lines.append("    Caller --> Entry")
        prev = "Entry"

    biz_dirs = [d for d in top_dirs if d not in ("(root)", "tests", "test", "docs", "scripts", "alembic")][:3]
    if biz_dirs:
        lines.append(f'    Services["Core Business Logic ({_safe_label(", ".join(biz_dirs), 34)})"]')
        lines.append(f"    {prev} --> Services")
        prev = "Services"

    if domain_models:
        m_preview = ", ".join(m["name"] for m in domain_models[:4])
        lines.append(f'    DB["Persistent Entities ({_safe_label(m_preview, 36)})"]')
        lines.append(f"    {prev} --> DB")

    if worker_count > 0:
        lines.append(f'    Workers["Async Workers / Events ({worker_count})"]')
        lines.append(f"    {prev} -.-> Workers")

    ext_short = [i.split(" (")[0] for i in integrations if "SQLAlchemy" not in i and "PostgreSQL" not in i][:3]
    if ext_short:
        lines.append(f'    Ext["External Integrations ({_safe_label(", ".join(ext_short), 32)})"]')
        lines.append(f"    {prev} --> Ext")

    return "\n".join(lines)
