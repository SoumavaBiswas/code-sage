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
    simpler_example: str | None
    updated_mastery: dict[str, Any]
    next_recommendation: str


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

        if question.options:
            is_correct = ans.lower() == expected.lower()
            score = 1.0 if is_correct else 0.0
            if is_correct:
                return {
                    "is_correct": True,
                    "score": 1.0,
                    "feedback": f"Exactly right! {question.explanation}",
                    "identified_misunderstanding": None,
                    "simpler_example": None,
                }
            analogy = (lesson.content_json or {}).get("analogy") if lesson else None
            return {
                "is_correct": False,
                "score": 0.0,
                "feedback": f"Not quite—you chose '{ans}', whereas in {project.name} the verified answer is '{expected}'. {question.explanation}",
                "identified_misunderstanding": f"Mixed up component ownership/behavior between '{ans}' and '{expected}' in {lesson.title if lesson else project.name}.",
                "simpler_example": analogy or f"Picture the workflow step by step: `{expected}` owns this specific handoff.",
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
        if not question.concept_id:
            return {
                "updated_mastery": {"status": "understood" if state["is_correct"] else "needs_revision"},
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
        "simpler_example": attempt.simpler_example,
        "updated_mastery": final_state.get("updated_mastery", {}),
        "next_recommendation": final_state.get("next_recommendation", ""),
    }
