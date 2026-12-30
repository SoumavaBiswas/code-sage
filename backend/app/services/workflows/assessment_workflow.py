"""LangGraph System-Understanding Assessment Workflow (KT Edition).

Tests ACTUAL SYSTEM UNDERSTANDING (business logic, entity lifecycles, module ownership,
end-to-end execution flows, failure behavior, debugging, and change impact)—NEVER
programming language syntax or generic memorization.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    CodeChunk,
    CodeEntity,
    CodeRelationship,
    Concept,
    ConceptMastery,
    Lesson,
    Project,
    QuizAttempt,
    QuizQuestion,
    User,
)
from app.services.llm_gateway import call_llm_json


class AssessmentState(TypedDict, total=False):
    user_answer: str
    is_correct: bool
    score: float
    feedback: str
    identified_misunderstanding: str | None
    misconception_type: str | None
    simpler_example: str | None
    updated_mastery: dict[str, Any]
    mastery_tier: str
    progressive_next_check: dict[str, Any] | None
    next_recommendation: str


def detect_engineering_misconceptions(
    *,
    learner_text: str,
    project_name: str,
    sys_model: dict[str, Any],
    lesson_title: str = "",
) -> dict[str, Any] | None:
    """Detect concrete software-architecture, deployment-boundary, async, data-ownership, or domain misconceptions.

    Grounded strictly in the connected project's verified System Knowledge Model—zero repo hardcoding.
    Returns `None` if no misconception is detected, otherwise:
      `{misconception_type, summary, corrective_explanation, analogy, follow_up_check}`
    """
    text = (learner_text or "").strip()
    low = text.lower()
    if len(low) < 8:
        return None

    scg = ((sys_model or {}).get("service_map") or {}).get("service_communication_graph") or {}
    boundaries = scg.get("deployment_boundaries") or {}
    scg_nodes = scg.get("nodes") or []
    dom_intel = (sys_model or {}).get("domain_intelligence") or {}
    dom_industry = dom_intel.get("industry") or {}
    dom_concepts = dom_intel.get("concepts") or []
    workflows = (sys_model or {}).get("workflows") or []

    # 1. Module vs Independently Deployed Microservice Confusion
    if not boundaries.get("is_multi_service_deployment") and any(
        k in low for k in ("microservice", "separate service", "separate container", "own container", "over http between", "network call between")
    ):
        in_proc_modules = [
            n for n in scg_nodes
            if n.get("boundary_category") in ("application_module", "internal_component")
        ]
        mentioned = next((n for n in in_proc_modules if n["name"].lower() in low or n["name"].lower().replace(" ", "") in low.replace(" ", "")), None)
        if mentioned or any(k in low for k in ("module", "service", "auth", "chat", "document", "call", "ingestion", "discovery")):
            target_name = mentioned["name"] if mentioned else "these backend modules"
            parent_lbl = (mentioned.get("parent_deployed_service") if mentioned else boundaries.get("primary_backend_label") or "the single backend application").replace("`", "")
            return {
                "misconception_type": "module_vs_microservice",
                "summary": f"Confused in-process module `{target_name}` with an independently deployed microservice.",
                "corrective_explanation": (
                    f"Good catch to pause here! In **{project_name}**, `{target_name}` is **NOT** a separate microservice or separate container — "
                    f"it is an **in-process application module** running inside **{parent_lbl}** (verified via `{boundaries.get('evidence_source', 'static analysis')}`). "
                    "Calls between modules inside that same process happen directly in memory (function/method calls), not over HTTP network hops."
                ),
                "analogy": (
                    "Think of departments inside one office building: walking down the hallway to ask Accounting a question (in-process module call) "
                    "is very different from shipping a package across the city to a separate branch office (microservice network call)."
                ),
                "follow_up_check": (
                    f"Since `{target_name}` runs inside **{parent_lbl}**, what happens to other modules in that same process if it crashes or needs a redeploy?"
                ),
            }

    # 2. External Business Domain vs Software/Tech Terminology Confusion
    ind_id = str(dom_industry.get("primary_domain_id") or "ambiguous")
    ind_name = str(dom_industry.get("primary_domain") or "")
    if ind_id not in ("ambiguous", "ai_dev_platform", "developer_tools") and dom_concepts:
        software_conflations = {
            "agent": ("ai agent", "llm agent", "autonomous agent", "software agent", "chatbot agent"),
            "broker": ("kafka broker", "message broker", "rabbitmq broker", "event broker"),
            "developer": ("software developer", "programmer", "coder", "engineer"),
            "guest": ("unauthenticated user", "anonymous user", "guest login"),
            "policy": ("security policy", "cors policy", "iam policy", "retry policy"),
        }
        for dc in dom_concepts:
            term_l = str(dc.get("term", "")).lower()
            bad_phrases = software_conflations.get(term_l, ())
            if term_l in low and any(bp in low for bp in bad_phrases):
                rw = (dc.get("industry_knowledge") or {}).get("real_world_definition") or dc.get("real_world_meaning", "")
                app_rep = (dc.get("project_knowledge") or {}).get("application_representation") or dc.get("application_representation", "")
                return {
                    "misconception_type": "domain_vs_software_term",
                    "summary": f"Confused external {ind_name} term `{dc['term']}` with a software/infrastructure concept.",
                    "corrective_explanation": (
                        f"Easy trap! Even though **{project_name}** uses modern software/AI tooling internally, "
                        f"its business domain is **{ind_name}**. Here, **`{dc['term']}`** refers to the real-world industry concept — NOT the software homonym.\n\n"
                        f"- **Real-world meaning:** {rw[:220]}\n"
                        f"- **In `{project_name}`:** {app_rep[:200]}"
                    ),
                    "analogy": f"Just like a 'table' means furniture in a restaurant app rather than a SQL table, `{dc['term']}` here belongs to **{ind_name}**.",
                    "follow_up_check": f"In your own words, what real-world role does `{dc['term']}` play in **{ind_name}**, and how does `{project_name}` store it?",
                }

    # 3. Synchronous vs Asynchronous Boundary Confusion
    async_wfs = [w for w in workflows if w.get("async_boundaries")]
    if async_wfs and any(k in low for k in ("synchronously", "blocks the http", "waits for the worker", "runs inside the api request", "waits until finished")):
        wf0 = async_wfs[0]
        ab = ", ".join(wf0.get("async_boundaries", [])[:2])
        return {
            "misconception_type": "sync_vs_async",
            "summary": f"Assumed async workflow `{wf0['name']}` executes synchronously inside the HTTP request.",
            "corrective_explanation": (
                f"In **{project_name}**, `{wf0['name']}` crosses a verified **asynchronous boundary** (`{ab}`). "
                "The API handler validates input, persists initial state, and enqueues work so the client gets a fast response — "
                "the background worker finishes the slow/retryable work independently."
            ),
            "analogy": (
                "It's like placing a coffee order at a counter: the cashier takes payment and prints a ticket immediately (sync API), "
                "while the barista makes the drink off the ticket rail (async worker)."
            ),
            "follow_up_check": "If the background worker is paused for 5 minutes while requests arrive, what happens to the queued work?",
        }

    # 4. Data Ownership / Frontend-to-DB Layer Confusion
    if any(k in low for k in ("frontend writes directly", "react writes directly", "browser queries postgres", "ui directly updates the database", "frontend connects directly to postgres")):
        return {
            "misconception_type": "data_ownership_confusion",
            "summary": "Attributed direct database persistence to the frontend UI layer.",
            "corrective_explanation": (
                f"In **{project_name}**, the frontend UI never connects directly to the database. "
                "The frontend sends authenticated HTTP/REST requests to backend API handlers, which validate business rules and persist state."
            ),
            "analogy": "A customer in a bank doesn't walk into the vault to edit the ledger — they hand a request to the teller, who verifies identity and updates the ledger.",
            "follow_up_check": "Which backend module validates the incoming request before writing to the database?",
        }

    # 5. Failure Propagation Blindness
    if any(k in low for k in ("nothing happens", "silently ignored", "always succeeds", "automatically fixes itself", "no impact")):
        err_wfs = [w for w in workflows if w.get("error_paths")]
        err_note = (
            f"Verified error paths such as `{', '.join(e['name'] for e in err_wfs[0]['error_paths'][:3])}` exist in `{err_wfs[0]['name']}`."
            if err_wfs
            else "Downstream failures propagate back along call boundaries unless explicit retries, timeouts, or outbox recovery are implemented."
        )
        return {
            "misconception_type": "failure_handling_confusion",
            "summary": "Underestimated downstream failure propagation and partial-state impact.",
            "corrective_explanation": (
                f"Production dependencies fail in real life! In **{project_name}**, {err_note} "
                "Always check whether a DB transaction rolls back cleanly and whether retries/idempotency exist."
            ),
            "analogy": "If the payment terminal loses internet mid-checkout, the cashier shouldn't mark the order paid without confirming settlement.",
            "follow_up_check": "If an external API call fails right after a database record is created, what state should that record end up in?",
        }

    # 6. Programming Syntax Instead of System Behavior
    if any(k in low for k in ("def keyword", "python syntax", "for loop", "it is a variable", "object oriented syntax", "type hint")):
        return {
            "misconception_type": "syntax_not_system",
            "summary": "Focused on programming-language syntax rather than system architecture and workflow behavior.",
            "corrective_explanation": (
                f"Let's zoom up from code syntax to **system behavior** in **{project_name}**: "
                f"for `{lesson_title or project_name}`, focus on what business action triggers this flow, which module owns the state change, and what breaks downstream."
            ),
            "analogy": "Instead of describing what ink a blueprint uses, describe which rooms connect and which walls bear load.",
            "follow_up_check": "What real-world trigger starts this flow, and which module owns the resulting state update?",
        }

    return None


def build_progressive_next_check(
    *,
    confidence: float,
    project_name: str,
    lesson_title: str,
    sys_model: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Generate a mastery-calibrated progressive next knowledge check (Tier 1 -> Tier 2 -> Tier 3)."""
    scg = ((sys_model or {}).get("service_map") or {}).get("service_communication_graph") or {}
    boundaries = scg.get("deployment_boundaries") or {}
    workflows = (sys_model or {}).get("workflows") or []
    wf0 = workflows[0] if workflows else None

    if confidence < 0.45:
        tier = "tier_1_foundational"
        mods = (boundaries.get("application_modules") or boundaries.get("deployed_services") or [lesson_title])[:3]
        return tier, {
            "tier": tier,
            "difficulty": "foundational",
            "prompt": (
                f"Foundational Check: In {project_name}, distinguish what is deployed separately ({', '.join((boundaries.get('deployed_services') or ['Backend'])[:2])}) "
                f"from in-process modules ({', '.join(mods)}). Which module owns the core responsibility of '{lesson_title}'?"
            ),
        }
    if confidence < 0.78:
        tier = "tier_2_applied_trace"
        wf_name = wf0["name"] if wf0 else lesson_title
        return tier, {
            "tier": tier,
            "difficulty": "applied",
            "prompt": (
                f"Applied Trace Check: Trace `{wf_name}` in {project_name} from incoming trigger to persistence/async handoff — "
                "which step runs synchronously and which step (if any) crosses an async or external boundary?"
            ),
        }
    tier = "tier_3_failure_and_impact"
    wf_name = wf0["name"] if wf0 else lesson_title
    return tier, {
        "tier": tier,
        "difficulty": "advanced",
        "prompt": (
            f"Senior Engineering Check: If a new mandatory field or downstream timeout occurs inside `{wf_name}` in {project_name}, "
            "what is the exact blast radius across modules, persisted models, error paths, and tests?"
        ),
    }


def generate_lesson_quiz(
    db: Session,
    *,
    project: Project,
    lesson: Lesson,
    user: User,
    difficulty: str | None = None,
    num_questions: int = 4,
) -> list[QuizQuestion]:
    """Generate grounded system-understanding quiz questions for a KT lesson."""
    target_diff = difficulty or user.default_difficulty or lesson.difficulty or "beginner"
    files = lesson.relevant_files or []
    symbols = lesson.relevant_symbols or []

    chunks = (
        db.scalars(
            select(CodeChunk)
            .where(CodeChunk.project_id == project.id, CodeChunk.file_path.in_(files[:5]))
            .limit(4)
        ).all()
        if files
        else []
    )
    entities = (
        db.scalars(
            select(CodeEntity)
            .where(CodeEntity.project_id == project.id, CodeEntity.file_path.in_(files[:5]))
            .limit(10)
        ).all()
        if files
        else []
    )
    all_project_files = list(
        db.scalars(select(CodeEntity.file_path).where(CodeEntity.project_id == project.id).distinct().limit(25)).all()
    )
    rels = (
        db.scalars(
            select(CodeRelationship)
            .where(
                CodeRelationship.project_id == project.id,
                or_(
                    CodeRelationship.source_name.in_(symbols[:8]),
                    CodeRelationship.target_name.in_(symbols[:8]),
                ),
            )
            .limit(12)
        ).all()
        if symbols
        else []
    )

    content = lesson.content_json or {}
    generated_specs: list[dict[str, Any]] = []

    llm_quiz = call_llm_json(
        system_prompt=(
            "You are a Senior Engineer designing knowledge-transfer checks for a developer onboarding onto this production codebase. "
            "CRITICAL: NEVER test programming language syntax or generic framework definitions. "
            "ONLY test system understanding: business workflows, module ownership, entity relationships, execution order, failure behavior, debugging, and change impact. "
            "Return JSON: {\"questions\": [{\"question_type\": \"mcq|identify_module|execution_flow|predict_behavior|debug_workflow|change_impact|explain\", "
            "\"prompt\": \"...\", \"code_snippet\": \"...or null\", \"options\": [\"...\"] (for mcq/identify_module, else []), "
            "\"correct_answer\": \"...\", \"explanation\": \"...\", \"file_path\": \"...\"}]}. "
            "Ground every option and file path strictly in the provided codebase facts."
        ),
        user_prompt=(
            f"Project: {project.name}\nLesson (Level {lesson.level}): {lesson.title}\n"
            f"Objective: {lesson.learning_objective}\n"
            f"Files: {files}\nSymbols: {symbols}\n"
            f"Observed Relationships: {[(r.source_name, r.relationship_type, r.target_name) for r in rels[:8]]}\n"
            f"Failure Scenarios: {content.get('what_can_go_wrong', '')[:500]}\n"
            f"Code Evidence:\n" + "\n---\n".join(c.content[:650] for c in chunks[:3])
        ),
        workflow_name="kt_quiz_generation",
        user=user,
        project_id=project.id,
        db=db,
        max_tokens=1900,
    )

    if llm_quiz and isinstance(llm_quiz.get("questions"), list) and llm_quiz["questions"]:
        generated_specs = llm_quiz["questions"][:num_questions]
    else:
        primary_file = files[0] if files else (chunks[0].file_path if chunks else project.name)
        primary_sym = symbols[0] if symbols else (entities[0].name if entities else lesson.title)
        primary_snippet = chunks[0].content[:650] if chunks else None
        distractor_files = [f for f in all_project_files if f not in files][:3]
        while len(distractor_files) < 3:
            distractor_files.append(f"unrelated_subsystem_{len(distractor_files)+1}/handler.py")

        # Q1: Module Ownership / Responsibility (MCQ)
        generated_specs.append(
            {
                "question_type": "identify_module",
                "prompt": (
                    f"A teammate needs to modify or investigate '{lesson.title}' inside {project.name}. "
                    f"Which module owns this responsibility?"
                ),
                "code_snippet": None,
                "options": [primary_file, *distractor_files[:3]],
                "correct_answer": primary_file,
                "explanation": (
                    f"`{primary_file}` owns key logic for '{lesson.title}'"
                    + (f" (including `{primary_sym}`)" if primary_sym else "")
                    + f". Start here when tracing or debugging this boundary."
                ),
                "file_path": primary_file,
            }
        )

        # Q2: Business Purpose / Architecture Trade-off (MCQ)
        generated_specs.append(
            {
                "question_type": "mcq",
                "prompt": f"From a system-architecture perspective, what business or operational responsibility does '{lesson.title}' fulfill in {project.name}?",
                "code_snippet": None,
                "options": [
                    lesson.learning_objective,
                    "Acts as a static build asset pipeline unrelated to runtime workflows",
                    "Bypasses all validation and writes raw client requests directly to disk",
                    "Replaces operating-system network drivers at kernel boot time",
                ],
                "correct_answer": lesson.learning_objective,
                "explanation": f"In {project.name}, '{lesson.title}' owns this responsibility: {lesson.learning_objective}",
                "file_path": primary_file,
            }
        )

        # Q3: Trace Execution Flow / Predict Failure Behavior (Open-ended)
        if rels:
            r0 = rels[0]
            generated_specs.append(
                {
                    "question_type": "predict_behavior",
                    "prompt": (
                        f"In {project.name}, `{r0.source_name}` interacts with `{r0.target_name}` ({r0.relationship_type.replace('_', ' ')}). "
                        f"What happens to the workflow if `{r0.target_name}` fails or becomes slow, and where would you investigate first?"
                    ),
                    "code_snippet": primary_snippet,
                    "options": [],
                    "correct_answer": (
                        f"Failure in {r0.target_name} directly impacts {r0.source_name} in {r0.evidence_file or primary_file}. "
                        f"{content.get('what_can_go_wrong', lesson.learning_objective)[:260]}"
                    ),
                    "explanation": (
                        f"Because `{r0.source_name}` depends on `{r0.target_name}` (`{r0.evidence_file or primary_file}`), "
                        "investigate error handling, timeouts, and partial state changes along that boundary."
                    ),
                    "file_path": r0.evidence_file or primary_file,
                }
            )
        else:
            generated_specs.append(
                {
                    "question_type": "execution_flow",
                    "prompt": (
                        f"Trace what happens when '{lesson.title}' runs in {project.name}: what triggers `{primary_sym}` in `{primary_file}`, "
                        "what business logic or state update does it perform, and what outcome does it return?"
                    ),
                    "code_snippet": primary_snippet,
                    "options": [],
                    "correct_answer": content.get("how_it_works_in_system") or lesson.learning_objective,
                    "explanation": content.get("bigger_picture") or lesson.learning_objective,
                    "file_path": primary_file,
                }
            )

        # Q4: Change Impact Analysis (Open-ended)
        generated_specs.append(
            {
                "question_type": "change_impact",
                "prompt": (
                    f"Suppose a new product requirement adds a mandatory attribute or business rule to `{primary_sym}` in `{primary_file}`. "
                    "Which neighboring components, callers, data records, or tests would you need to check before shipping?"
                ),
                "code_snippet": None,
                "options": [],
                "correct_answer": (
                    f"Check `{primary_file}`, callers/dependencies ({', '.join(r.source_name for r in rels[:3]) or 'upstream handlers'}), "
                    "data schema compatibility, and regression tests."
                ),
                "explanation": (
                    f"Any contract or rule change in `{primary_file}` requires checking upstream callers, persistent schema/models, "
                    "and automated tests covering this workflow."
                ),
                "file_path": primary_file,
            }
        )

    created: list[QuizQuestion] = []
    for spec in generated_specs[:num_questions]:
        q = QuizQuestion(
            project_id=project.id,
            lesson_id=lesson.id,
            concept_id=lesson.concept_id,
            question_type=spec.get("question_type", "mcq"),
            difficulty=target_diff,
            prompt=spec["prompt"],
            code_snippet=spec.get("code_snippet"),
            options=spec.get("options") or [],
            correct_answer=str(spec.get("correct_answer", "")),
            explanation=str(spec.get("explanation", "")),
            source_reference={"file_path": spec.get("file_path") or (files[0] if files else None)},
        )
        db.add(q)
        created.append(q)

    db.commit()
    for q in created:
        db.refresh(q)
    return created


def run_assessment_workflow(
    db: Session,
    *,
    user: User,
    project: Project,
    question: QuizQuestion,
    user_answer: str,
) -> dict[str, Any]:
    """Evaluate conceptual system understanding, re-explain workflow on gaps, and update SM-2 mastery."""

    lesson = db.get(Lesson, question.lesson_id)
    concept = db.get(Concept, question.concept_id) if question.concept_id else None

    def evaluate_answer(state: AssessmentState) -> AssessmentState:
        ans = state["user_answer"].strip()
        expected = question.correct_answer.strip()
        sys_model = (project.architecture_summary or {}).get("system_model") or {}

        # Always run targeted engineering misconception detection FIRST!
        misconception = detect_engineering_misconceptions(
            learner_text=ans,
            project_name=project.name,
            sys_model=sys_model,
            lesson_title=lesson.title if lesson else project.name,
        )

        if question.options:
            is_correct = ans.lower() == expected.lower()
            score = 1.0 if is_correct else 0.0
            if is_correct:
                return {
                    "is_correct": True,
                    "score": 1.0,
                    "feedback": f"Exactly right! {question.explanation}",
                    "identified_misunderstanding": None,
                    "misconception_type": None,
                    "simpler_example": None,
                }
            analogy = (lesson.content_json or {}).get("analogy") if lesson else None
            return {
                "is_correct": False,
                "score": 0.0,
                "feedback": f"Not quite—you chose '{ans}', whereas in {project.name} the verified answer is '{expected}'. {question.explanation}",
                "identified_misunderstanding": (
                    misconception["summary"]
                    if misconception
                    else f"Mixed up component ownership/behavior between '{ans}' and '{expected}' in {lesson.title if lesson else project.name}."
                ),
                "misconception_type": misconception["misconception_type"] if misconception else "ownership_mismatch",
                "simpler_example": (misconception["analogy"] if misconception else analogy) or f"Picture the workflow step by step: `{expected}` owns this specific handoff.",
            }

        # If a concrete engineering misconception was detected in an open-ended answer, address it directly!
        if misconception:
            return {
                "is_correct": False,
                "score": 0.2,
                "feedback": f"{misconception['corrective_explanation']}\n\n**Next check:** {misconception['follow_up_check']}",
                "identified_misunderstanding": misconception["summary"],
                "misconception_type": misconception["misconception_type"],
                "simpler_example": misconception["analogy"],
            }

        # Open-ended conceptual evaluation (execution_flow, predict_behavior, debug_workflow, change_impact, explain)
        llm_eval = call_llm_json(
            system_prompt=(
                "You are a supportive senior engineer evaluating a teammate's conceptual understanding of a production system "
                "(workflow, ownership, failure behavior, or change impact—NOT exact wording memorization). "
                "Return JSON: {\"is_correct\": bool, \"score\": 0.0-1.0, \"feedback\": \"clear conversational feedback\", "
                "\"identified_misunderstanding\": \"...or null\", \"simpler_example\": \"simpler operational analogy or null\"}."
            ),
            user_prompt=(
                f"Question ({question.question_type}): {question.prompt}\n"
                f"Expected System Understanding: {expected}\n"
                f"Developer's Answer: {ans}"
            ),
            workflow_name="kt_quiz_evaluation",
            user=user,
            project_id=project.id,
            db=db,
            max_tokens=700,
        )
        if llm_eval and isinstance(llm_eval, dict) and "is_correct" in llm_eval:
            return {
                "is_correct": bool(llm_eval["is_correct"]),
                "score": float(llm_eval.get("score", 1.0 if llm_eval["is_correct"] else 0.3)),
                "feedback": str(llm_eval.get("feedback", question.explanation)),
                "identified_misunderstanding": llm_eval.get("identified_misunderstanding"),
                "simpler_example": llm_eval.get("simpler_example"),
            }

        ans_tokens = set(re.findall(r"[a-z0-9_./-]{3,}", ans.lower()))
        ref_tokens = set(
            re.findall(
                r"[a-z0-9_./-]{3,}",
                f"{expected} {question.explanation} {lesson.title if lesson else ''} {' '.join(lesson.relevant_files if lesson else [])}".lower(),
            )
        )
        overlap = len(ans_tokens.intersection(ref_tokens))
        ratio = overlap / max(1, min(len(ref_tokens), 8))
        is_correct = len(ans_tokens) >= 5 and (ratio >= 0.25 or overlap >= 2)
        score = min(1.0, round(0.45 + ratio * 0.55, 2)) if is_correct else round(ratio * 0.5, 2)

        if is_correct:
            return {
                "is_correct": True,
                "score": score,
                "feedback": f"Strong system intuition! You identified the right workflow/impact considerations. Key KT takeaway: {question.explanation}",
                "identified_misunderstanding": None,
                "simpler_example": None,
            }
        analogy = (lesson.content_json or {}).get("analogy") if lesson else None
        return {
            "is_correct": False,
            "score": score,
            "feedback": f"Good direction, though let's sharpen the system boundary. Key takeaway: {question.explanation}",
            "identified_misunderstanding": f"Missed key component ownership, upstream/downstream callers, or failure impact in {lesson.title if lesson else 'this workflow'}.",
            "simpler_example": analogy or "Trace what enters the component, what state it reads/writes, and which callers depend on its response.",
        }

    def update_mastery_sm2(state: AssessmentState) -> AssessmentState:
        now = datetime.now(timezone.utc)
        sys_model = (project.architecture_summary or {}).get("system_model") or {}
        if not question.concept_id:
            est_conf = 0.75 if state["is_correct"] else 0.25
            tier, next_chk = build_progressive_next_check(
                confidence=est_conf,
                project_name=project.name,
                lesson_title=lesson.title if lesson else project.name,
                sys_model=sys_model,
            )
            return {
                "updated_mastery": {"status": "understood" if state["is_correct"] else "needs_revision", "confidence": est_conf},
                "mastery_tier": tier,
                "progressive_next_check": next_chk,
                "next_recommendation": "Ready for the next onboarding module." if state["is_correct"] else "Trace the workflow again with the Senior Engineer Tutor.",
            }

        mastery = db.scalar(
            select(ConceptMastery).where(
                ConceptMastery.user_id == user.id,
                ConceptMastery.project_id == project.id,
                ConceptMastery.concept_id == question.concept_id,
            )
        )
        if mastery is None:
            mastery = ConceptMastery(
                user_id=user.id,
                project_id=project.id,
                concept_id=question.concept_id,
                status="learning",
                confidence=0.3,
                quiz_score=0,
                total_questions=0,
                misunderstandings=[],
                review_interval_days=1,
                ease_factor=2.5,
            )
            db.add(mastery)

        mastery.total_questions += 1
        if state["is_correct"]:
            mastery.quiz_score += 1
            q_grade = 5 if state["score"] >= 0.9 else 4
            mastery.ease_factor = max(1.3, round(mastery.ease_factor + (0.1 - (5 - q_grade) * (0.08 + (5 - q_grade) * 0.02)), 2))
            mastery.review_interval_days = max(1, round(mastery.review_interval_days * mastery.ease_factor))
            mastery.confidence = min(1.0, round(mastery.confidence * 0.5 + 0.5 * state["score"] + 0.15, 2))
            mastery.status = "mastered" if mastery.confidence >= 0.85 and mastery.quiz_score >= 2 else "understood"
            next_rec = "You have a solid grasp of this subsystem's behavior—ready to move on to the next KT session!"
        else:
            mastery.review_interval_days = 1
            mastery.ease_factor = max(1.3, round(mastery.ease_factor - 0.2, 2))
            mastery.confidence = max(0.1, round(mastery.confidence * 0.7, 2))
            mastery.status = "needs_revision"
            if state.get("identified_misunderstanding"):
                existing_m = list(mastery.misunderstandings or [])
                existing_m.append(state["identified_misunderstanding"])
                mastery.misunderstandings = existing_m[-8:]
            next_rec = "Use 'Trace execution flow' or 'Real-world analogy' in the Tutor panel, then retry this system check."

        mastery.last_reviewed_at = now
        mastery.next_review_at = now + timedelta(days=mastery.review_interval_days)
        db.flush()

        tier, next_chk = build_progressive_next_check(
            confidence=mastery.confidence,
            project_name=project.name,
            lesson_title=lesson.title if lesson else project.name,
            sys_model=sys_model,
        )
        return {
            "updated_mastery": {
                "project_id": project.id,
                "user_id": user.id,
                "concept": concept.slug if concept else question.concept_id,
                "concept_name": concept.name if concept else "",
                "status": mastery.status,
                "confidence": mastery.confidence,
                "quiz_score": mastery.quiz_score,
                "total_questions": mastery.total_questions,
                "next_review_at": mastery.next_review_at.isoformat() if mastery.next_review_at else None,
            },
            "mastery_tier": tier,
            "progressive_next_check": next_chk,
            "next_recommendation": next_rec,
        }

    graph = StateGraph(AssessmentState)
    graph.add_node("evaluate_answer", evaluate_answer)
    graph.add_node("update_mastery_sm2", update_mastery_sm2)
    graph.add_edge(START, "evaluate_answer")
    graph.add_edge("evaluate_answer", "update_mastery_sm2")
    graph.add_edge("update_mastery_sm2", END)

    final_state: AssessmentState = graph.compile().invoke({"user_answer": user_answer})

    attempt = QuizAttempt(
        user_id=user.id,
        project_id=project.id,
        lesson_id=question.lesson_id,
        quiz_question_id=question.id,
        user_answer=user_answer,
        is_correct=final_state["is_correct"],
        score=final_state["score"],
        feedback=final_state["feedback"],
        identified_misunderstanding=final_state.get("identified_misunderstanding"),
        simpler_example=final_state.get("simpler_example"),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "quiz_question_id": question.id,
        "is_correct": attempt.is_correct,
        "score": attempt.score,
        "correct_answer": question.correct_answer,
        "explanation": question.explanation,
        "feedback": attempt.feedback,
        "identified_misunderstanding": attempt.identified_misunderstanding,
        "misconception_type": final_state.get("misconception_type"),
        "simpler_example": attempt.simpler_example,
        "updated_mastery": final_state.get("updated_mastery", {}),
        "mastery_tier": final_state.get("mastery_tier"),
        "progressive_next_check": final_state.get("progressive_next_check"),
        "next_recommendation": final_state.get("next_recommendation", ""),
    }
