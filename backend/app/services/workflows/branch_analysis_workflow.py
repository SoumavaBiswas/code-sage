"""LangGraph Branch Analysis ('Learn My Changes') Workflow:
Fetch changes -> Analyze diffs -> Identify changed symbols -> Resolve dependencies ->
Generate 8-part change mini-course grounded strictly in observed diffs."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import redact_secrets
from app.models import BranchComparison, CodeEntity, CodeRelationship, Project, Repository, User
from app.services.github_service import compute_git_diff
from app.services.llm_gateway import call_llm_json


class BranchAnalysisState(TypedDict, total=False):
    raw_diff: dict[str, Any]
    changed_symbols: list[dict[str, Any]]
    impacted_dependencies: list[dict[str, Any]]
    mini_course: dict[str, Any]


def run_branch_analysis_workflow(
    db: Session,
    *,
    user: User,
    project: Project,
    repo: Repository,
    base_ref: str,
    head_ref: str,
) -> BranchComparison:
    """Compare branches or commit ranges and generate an 8-part Learn My Changes mini-course."""
    if not repo.local_path:
        raise ValueError("Repository has not been cloned or indexed locally yet. Please index the project first.")

    def fetch_changes(state: BranchAnalysisState) -> BranchAnalysisState:
        diff_data = compute_git_diff(repo.local_path or "", base_ref, head_ref)
        diff_data["patch"] = redact_secrets(diff_data.get("patch", ""))
        return {"raw_diff": diff_data}

    def identify_changed_symbols(state: BranchAnalysisState) -> BranchAnalysisState:
        diff = state["raw_diff"]
        all_changed_files = diff["added_files"] + diff["modified_files"] + diff["deleted_files"]
        patch = diff.get("patch", "")

        # Extract hunk headers and added/removed definitions directly from unified diff
        changed_syms: list[dict[str, Any]] = []
        seen: set[str] = set()
        current_file = ""
        for line in patch.splitlines():
            if line.startswith("+++ b/"):
                current_file = line[6:].strip()
            elif line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
                m = re.search(
                    r"\b(?:async\s+def|def|class|function|interface|struct|fn|func)\s+([A-Za-z_][A-Za-z0-9_]*)",
                    line,
                )
                if m:
                    sym = m.group(1)
                    key = f"{current_file}:{sym}"
                    if key not in seen:
                        seen.add(key)
                        changed_syms.append(
                            {
                                "symbol": sym,
                                "file_path": current_file,
                                "change_kind": "added" if line.startswith("+") else "removed_or_modified",
                                "snippet": line[:180],
                            }
                        )

        # Also pull indexed entities living inside modified files
        if all_changed_files:
            ents = db.scalars(
                select(CodeEntity)
                .where(
                    CodeEntity.repository_id == repo.id,
                    CodeEntity.file_path.in_(all_changed_files[:40]),
                    CodeEntity.entity_type != "module",
                )
                .limit(30)
            ).all()
            for e in ents:
                key = f"{e.file_path}:{e.name}"
                if key not in seen:
                    seen.add(key)
                    changed_syms.append(
                        {
                            "symbol": e.name,
                            "file_path": e.file_path,
                            "change_kind": "modified_file_symbol",
                            "entity_type": e.entity_type,
                            "snippet": e.signature or e.name,
                        }
                    )

        return {"changed_symbols": changed_syms[:35]}

    def resolve_dependencies(state: BranchAnalysisState) -> BranchAnalysisState:
        sym_names = [s["symbol"] for s in state.get("changed_symbols", [])]
        impacted: list[dict[str, Any]] = []
        if sym_names:
            rels = db.scalars(
                select(CodeRelationship)
                .where(
                    CodeRelationship.project_id == project.id,
                    or_(
                        CodeRelationship.source_name.in_(sym_names),
                        CodeRelationship.target_name.in_(sym_names),
                    ),
                )
                .limit(25)
            ).all()
            for r in rels:
                impacted.append(
                    {
                        "source": r.source_name,
                        "target": r.target_name,
                        "type": r.relationship_type,
                        "is_inferred": r.is_inferred,
                        "evidence_file": r.evidence_file,
                        "evidence_line": r.evidence_line,
                    }
                )
        return {"impacted_dependencies": impacted}

    def generate_change_curriculum(state: BranchAnalysisState) -> BranchAnalysisState:
        diff = state["raw_diff"]
        syms = state.get("changed_symbols", [])
        deps = state.get("impacted_dependencies", [])

        added = diff["added_files"]
        modified = diff["modified_files"]
        deleted = diff["deleted_files"]
        commits = diff.get("commits", [])

        # Try LLM synthesis if available; strictly instruct not to invent intent
        llm_course = call_llm_json(
            system_prompt=(
                "You are CodeSage teaching a developer about code changes (often generated by an AI coding agent). "
                "NEVER invent intent behind the change—explicitly distinguish OBSERVED diff facts from INFERRED purpose. "
                "Return JSON with keys: what_changed, problem_addressed, new_components, how_it_works, "
                "component_interactions, impact_on_existing_code, before_you_modify (array of strings), edge_cases (array of strings)."
            ),
            user_prompt=(
                f"Repository: {repo.name} ({base_ref}..{head_ref})\n"
                f"Added files: {added}\nModified files: {modified}\nDeleted files: {deleted}\n"
                f"Commits: {commits[:10]}\n"
                f"Changed symbols: {syms[:15]}\n"
                f"Connected dependencies: {deps[:12]}\n"
                f"Diff excerpt:\n{diff.get('patch', '')[:5000]}"
            ),
            workflow_name="branch_change_curriculum",
            user=user,
            project_id=project.id,
            db=db,
            max_tokens=1600,
        )

        if llm_course and isinstance(llm_course, dict) and llm_course.get("what_changed"):
            mini_course = llm_course
        else:
            commit_msgs = "; ".join(c["message"] for c in commits[:4]) if commits else "No commit messages found in range."
            sym_list_8 = ", ".join(f"`{s['symbol']}`" for s in syms[:8])
            sym_list_4 = ", ".join(f"`{s['symbol']}`" for s in syms[:4])
            mini_course = {
                "what_changed": (
                    f"**Observed:** Comparing `{base_ref}` → `{head_ref}` in `{repo.name}` shows "
                    f"**{len(added)} new file(s)**, **{len(modified)} modified file(s)**, and **{len(deleted)} deleted file(s)** "
                    f"affecting **{len(syms)} symbol(s)** across {len(commits)} commit(s)."
                ),
                "problem_addressed": (
                    f"**Observed commit messages:** {commit_msgs}\n"
                    f"**Inferred scope (grounded in changed paths):** Changes concentrate on "
                    + (", ".join(f"`{f}`" for f in (added + modified)[:5]) or "repository files")
                    + ". Review the commit messages and tests to confirm full business intent."
                ),
                "new_components": (
                    f"**Observed new files:** {', '.join(f'`{f}`' for f in added[:8])}"
                    if added
                    else "No brand-new files were added; changes modify existing modules."
                )
                + (
                    f"\n**Observed new/updated symbols:** {sym_list_8}"
                    if syms
                    else ""
                ),
                "how_it_works": (
                    "Start by reading the newly added definitions and then inspect each modified hunk in order: "
                    + (", ".join(f"`{s['symbol']}` in `{s['file_path']}`" for s in syms[:6]) or "see the diff summary below.")
                ),
                "component_interactions": (
                    "Observed & inferred dependency edges touching these symbols:\n"
                    + "\n".join(
                        f"- `{d['source']}` → `{d['target']}` (`{d['type']}`, {'inferred' if d['is_inferred'] else 'observed'})"
                        for d in deps[:8]
                    )
                    if deps
                    else "No cross-symbol callers were flagged in the static graph—check runtime imports and dynamic routes."
                ),
                "impact_on_existing_code": (
                    f"Existing files modified ({len(modified)}): {', '.join(f'`{f}`' for f in modified[:8]) or 'None'}. "
                    f"Deleted files ({len(deleted)}): {', '.join(f'`{f}`' for f in deleted[:5]) or 'None'}."
                ),
                "before_you_modify": [
                    f"Check all callers of changed symbols ({sym_list_4 or 'modified functions'}) before altering parameter lists or return shapes.",
                    "Verify whether any newly added dependencies or environment variables are required.",
                    "Run existing unit/integration tests covering the modified files.",
                ],
                "edge_cases": [
                    "Null, empty, or malformed inputs hitting newly introduced code paths.",
                    "Backward compatibility with callers or database rows created before this branch.",
                    "Error handling and cleanup if external calls or file I/O fail midway.",
                ],
            }

        return {"mini_course": mini_course}

    graph = StateGraph(BranchAnalysisState)
    graph.add_node("fetch_changes", fetch_changes)
    graph.add_node("identify_changed_symbols", identify_changed_symbols)
    graph.add_node("resolve_dependencies", resolve_dependencies)
    graph.add_node("generate_change_curriculum", generate_change_curriculum)

    graph.add_edge(START, "fetch_changes")
    graph.add_edge("fetch_changes", "identify_changed_symbols")
    graph.add_edge("identify_changed_symbols", "resolve_dependencies")
    graph.add_edge("resolve_dependencies", "generate_change_curriculum")
    graph.add_edge("generate_change_curriculum", END)

    final_state: BranchAnalysisState = graph.compile().invoke({})
    raw_diff = final_state["raw_diff"]

    comparison = BranchComparison(
        project_id=project.id,
        repository_id=repo.id,
        user_id=user.id,
        base_ref=base_ref,
        head_ref=head_ref,
        diff_summary={
            "range": raw_diff["range"],
            "added_files": raw_diff["added_files"],
            "modified_files": raw_diff["modified_files"],
            "deleted_files": raw_diff["deleted_files"],
            "stat_summary": raw_diff["stat_summary"],
            "commits": raw_diff["commits"],
            "patch_preview": raw_diff["patch"][:12000],
        },
        changed_symbols=final_state.get("changed_symbols", []),
        mini_course=final_state.get("mini_course", {}),
    )
    db.add(comparison)
    db.commit()
    db.refresh(comparison)
    return comparison
