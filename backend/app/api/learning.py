"""Course, Lessons, Streaming AI Tutor, Quizzes, Glossary, Progress, Bookmarks, History,
Observability, and Learn My Changes endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_user_project
from app.core.database import get_db
from app.models import (
    Bookmark,
    BranchComparison,
    CodeChunk,
    Concept,
    ConceptMastery,
    ConceptPrerequisite,
    Conversation,
    Course,
    GlossaryEntry,
    LearnerProgress,
    Lesson,
    LLMCallLog,
    Message,
    Project,
    QuizAttempt,
    QuizQuestion,
    Repository,
    User,
)
from app.schemas.schemas import (
    BookmarkCreateRequest,
    BranchCompareRequest,
    CheckpointEvaluateResponse,
    CheckpointSubmitRequest,
    CourseResponse,
    GlossaryEntryResponse,
    LessonCompleteRequest,
    LessonDetailResponse,
    LessonProgressUpdateRequest,
    LessonSummaryResponse,
    QuizAttemptResultResponse,
    QuizGenerateRequest,
    QuizQuestionResponse,
    QuizSubmitRequest,
    TutorChatRequest,
    TutorMessageResponse,
)
from app.services.github_service import GitHubError, list_local_git_refs
from app.services.llm_gateway import stream_llm_text
from app.services.workflows.assessment_workflow import (
    generate_lesson_quiz,
    run_assessment_workflow,
)
from app.services.workflows.branch_analysis_workflow import run_branch_analysis_workflow
from app.services.workflows.teaching_workflow import run_teaching_workflow

router = APIRouter(tags=["learning"])


# --- Course & Lessons ---

@router.get("/api/projects/{project_id}/course", response_model=CourseResponse)
def get_project_course(
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CourseResponse:
    course = db.scalar(
        select(Course).where(Course.project_id == project.id).order_by(Course.version.desc())
    )
    if not course:
        raise HTTPException(
            status_code=404,
            detail="Course has not been generated yet. Run indexing for this project first.",
        )

    lessons = db.scalars(
        select(Lesson)
        .where(Lesson.course_id == course.id)
        .order_by(Lesson.level, Lesson.order_index)
    ).all()

    progress_map = {
        p.lesson_id: p
        for p in db.scalars(
            select(LearnerProgress).where(
                LearnerProgress.project_id == project.id,
                LearnerProgress.user_id == current_user.id,
            )
        ).all()
    }

    concepts = db.scalars(select(Concept).where(Concept.project_id == project.id)).all()
    prereqs = db.scalars(
        select(ConceptPrerequisite).where(ConceptPrerequisite.project_id == project.id)
    ).all()
    concept_id_to_slug = {c.id: c.slug for c in concepts}

    lesson_summaries = []
    for l in lessons:
        lp = progress_map.get(l.id)
        lesson_summaries.append(
            LessonSummaryResponse(
                id=l.id,
                course_id=l.course_id,
                project_id=l.project_id,
                concept_id=l.concept_id,
                level=l.level,
                chapter_title=l.chapter_title,
                order_index=l.order_index,
                title=l.title,
                learning_objective=l.learning_objective,
                difficulty=l.difficulty,
                estimated_minutes=l.estimated_minutes,
                prerequisites=l.prerequisites or [],
                relevant_files=l.relevant_files or [],
                relevant_symbols=l.relevant_symbols or [],
                is_outdated=l.is_outdated,
                outdated_reason=l.outdated_reason,
                learner_status=lp.status if lp else "not_started",
                completed_at=lp.completed_at if lp else None,
            )
        )

    return CourseResponse(
        id=course.id,
        project_id=course.project_id,
        title=course.title,
        subtitle=course.subtitle,
        overview=course.overview,
        architecture_diagram_mermaid=course.architecture_diagram_mermaid,
        total_lessons=len(lesson_summaries),
        estimated_minutes=course.estimated_minutes,
        generated_from_commit=course.generated_from_commit,
        version=course.version,
        lessons=lesson_summaries,
        concept_graph={
            "nodes": [
                {"id": c.id, "slug": c.slug, "name": c.name, "difficulty": c.difficulty, "category": c.category}
                for c in concepts
            ],
            "edges": [
                {
                    "concept": concept_id_to_slug.get(pr.concept_id, pr.concept_id),
                    "requires": concept_id_to_slug.get(pr.prerequisite_concept_id, pr.prerequisite_concept_id),
                }
                for pr in prereqs
            ],
        },
    )


@router.get("/api/projects/{project_id}/lessons", response_model=list[LessonSummaryResponse])
def list_project_lessons(
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LessonSummaryResponse]:
    course_resp = get_project_course(project=project, current_user=current_user, db=db)
    return course_resp.lessons


@router.get("/api/lessons/{lesson_id}", response_model=LessonDetailResponse)
def get_lesson_detail(
    lesson_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LessonDetailResponse:
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    project = db.get(Project, lesson.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Lesson not found.")

    lp = db.scalar(
        select(LearnerProgress).where(
            LearnerProgress.user_id == current_user.id,
            LearnerProgress.lesson_id == lesson.id,
        )
    )
    if lp is None:
        lp = LearnerProgress(
            user_id=current_user.id,
            project_id=project.id,
            lesson_id=lesson.id,
            status="in_progress",
            difficulty_mode=current_user.default_difficulty,
        )
        db.add(lp)
        db.commit()
        db.refresh(lp)

    # Fetch live code snippets matching the lesson's relevant files
    snippets: list[dict[str, Any]] = []
    if lesson.relevant_files:
        chunks = db.scalars(
            select(CodeChunk)
            .where(CodeChunk.project_id == project.id, CodeChunk.file_path.in_(lesson.relevant_files[:5]))
            .limit(4)
        ).all()
        for c in chunks:
            snippets.append(
                {
                    "file_path": c.file_path,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "language": c.language,
                    "symbol_name": c.symbol_name,
                    "content": c.content,
                }
            )

    return LessonDetailResponse(
        id=lesson.id,
        course_id=lesson.course_id,
        project_id=lesson.project_id,
        concept_id=lesson.concept_id,
        level=lesson.level,
        chapter_title=lesson.chapter_title,
        order_index=lesson.order_index,
        title=lesson.title,
        learning_objective=lesson.learning_objective,
        difficulty=lesson.difficulty,
        estimated_minutes=lesson.estimated_minutes,
        prerequisites=lesson.prerequisites or [],
        relevant_files=lesson.relevant_files or [],
        relevant_symbols=lesson.relevant_symbols or [],
        is_outdated=lesson.is_outdated,
        outdated_reason=lesson.outdated_reason,
        learner_status=lp.status,
        completed_at=lp.completed_at,
        content_json=lesson.content_json or {},
        knowledge_checks=lesson.knowledge_checks or [],
        completion_criteria=lesson.completion_criteria,
        version=lesson.version,
        last_section_index=lp.last_section_index or 0,
        code_snippets=snippets,
    )


@router.post("/api/lessons/{lesson_id}/progress")
def update_lesson_step_progress(
    lesson_id: str,
    payload: LessonProgressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Persist the learner's current KT teaching step so they resume at the exact checkpoint."""
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    project = db.get(Project, lesson.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Lesson not found.")

    lp = db.scalar(
        select(LearnerProgress).where(
            LearnerProgress.user_id == current_user.id,
            LearnerProgress.lesson_id == lesson.id,
        )
    )
    if lp is None:
        lp = LearnerProgress(
            user_id=current_user.id,
            project_id=project.id,
            lesson_id=lesson.id,
            status="in_progress",
            difficulty_mode=current_user.default_difficulty,
        )
        db.add(lp)

    lp.last_section_index = payload.last_section_index
    lp.time_spent_seconds = (lp.time_spent_seconds or 0) + payload.time_spent_seconds
    if lp.status == "not_started":
        lp.status = "in_progress"
    db.commit()
    return {"lesson_id": lesson.id, "last_section_index": lp.last_section_index, "status": lp.status}


@router.post("/api/lessons/{lesson_id}/checkpoint", response_model=CheckpointEvaluateResponse)
def evaluate_lesson_checkpoint(
    lesson_id: str,
    payload: CheckpointSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckpointEvaluateResponse:
    """Evaluate a learner's inline interactive KT checkpoint answer and advance if understood."""
    import re
    from datetime import timedelta
    from app.services.llm_gateway import call_llm_json

    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    project = db.get(Project, lesson.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Lesson not found.")

    steps = (lesson.content_json or {}).get("kt_steps") or []
    if payload.step_index < 0 or payload.step_index >= len(steps):
        raise HTTPException(status_code=400, detail="Invalid teaching step index.")
    step = steps[payload.step_index]
    cp = step.get("checkpoint")
    if not cp:
        raise HTTPException(status_code=400, detail="This teaching step does not have a checkpoint.")

    ans = payload.answer.strip()
    expected = str(cp.get("expected_reasoning") or cp.get("correct_explanation") or "")
    correct_expl = str(cp.get("correct_explanation") or expected)
    hint = str(cp.get("hint") or "")

    is_correct = False
    score = 0.0
    feedback = ""
    misunderstanding: str | None = None
    simpler_analogy: str | None = None

    llm_eval = call_llm_json(
        system_prompt=(
            "You are a warm, encouraging Senior Staff Engineer evaluating a developer's answer during a live 1-on-1 KT session. "
            "Judge conceptual system understanding, NOT exact phrasing. "
            "If correct: acknowledge what they got right and reinforce why it matters in this codebase. "
            "If incorrect or incomplete: gently explain the misunderstanding, offer a short relatable analogy, and give a hint to help them rethink. "
            "Return JSON: {\"is_correct\": bool, \"score\": 0.0-1.0, \"feedback\": \"...\", "
            "\"identified_misunderstanding\": \"...or null\", \"simpler_analogy\": \"...or null\"}."
        ),
        user_prompt=(
            f"Lesson: {lesson.title}\nStep: {step.get('title')}\n"
            f"Context: {str(step.get('narrative', ''))[:700]}\n"
            f"Checkpoint Question: {cp.get('prompt')}\n"
            f"Expected Reasoning: {expected}\n"
            f"Learner's Response: {ans}"
        ),
        workflow_name="kt_checkpoint_eval",
        user=current_user,
        project_id=project.id,
        db=db,
        max_tokens=700,
    )

    if llm_eval and isinstance(llm_eval, dict) and "is_correct" in llm_eval:
        is_correct = bool(llm_eval["is_correct"])
        score = float(llm_eval.get("score", 1.0 if is_correct else 0.35))
        feedback = str(llm_eval.get("feedback") or correct_expl)
        misunderstanding = llm_eval.get("identified_misunderstanding")
        simpler_analogy = llm_eval.get("simpler_analogy")
    else:
        # Conceptual token & reasoning evaluator when offline
        ans_tokens = set(re.findall(r"[a-z0-9_]{3,}", ans.lower()))
        ref_tokens = set(re.findall(r"[a-z0-9_]{3,}", f"{expected} {correct_expl} {hint}".lower()))
        stop = {"the", "and", "that", "this", "with", "for", "from", "into", "when", "they", "have", "each", "should", "would"}
        ans_clean = ans_tokens - stop
        ref_clean = ref_tokens - stop
        overlap = len(ans_clean.intersection(ref_clean))
        is_correct = len(ans_clean) >= 4 and (overlap >= 2 or (len(ref_clean) > 0 and overlap / min(len(ref_clean), 8) >= 0.25))
        score = min(1.0, round(0.55 + 0.1 * overlap, 2)) if is_correct else round(min(0.45, 0.15 * overlap), 2)
        if is_correct:
            feedback = f"Nice reasoning! {correct_expl}"
        else:
            feedback = f"Good instinct, though let's sharpen one piece of the system picture. {hint or 'Think about ownership and lifecycle across the workflow.'}"
            misunderstanding = f"Answer didn't yet capture the core boundary behind '{step.get('title')}'."
            simpler_analogy = (
                "Think of a relay team where each runner owns one clearly defined leg of the race and passes a clean baton—keeping each component's state and responsibility separate prevents side effects from tangling together."
            )

    # Persist step progression & ConceptMastery memory
    now = datetime.now(timezone.utc)
    next_idx = min(len(steps) - 1, payload.step_index + 1) if is_correct else payload.step_index
    lp = db.scalar(
        select(LearnerProgress).where(
            LearnerProgress.user_id == current_user.id,
            LearnerProgress.lesson_id == lesson.id,
        )
    )
    if lp is None:
        lp = LearnerProgress(
            user_id=current_user.id,
            project_id=project.id,
            lesson_id=lesson.id,
            status="in_progress",
            difficulty_mode=current_user.default_difficulty,
        )
        db.add(lp)
    if is_correct:
        lp.last_section_index = max(lp.last_section_index or 0, next_idx)

    if lesson.concept_id:
        mastery = db.scalar(
            select(ConceptMastery).where(
                ConceptMastery.user_id == current_user.id,
                ConceptMastery.project_id == project.id,
                ConceptMastery.concept_id == lesson.concept_id,
            )
        )
        if mastery is None:
            mastery = ConceptMastery(
                user_id=current_user.id,
                project_id=project.id,
                concept_id=lesson.concept_id,
                status="learning",
                confidence=0.35,
                quiz_score=0,
                total_questions=0,
                misunderstandings=[],
                review_interval_days=1,
                ease_factor=2.5,
            )
            db.add(mastery)
        mastery.total_questions = (mastery.total_questions or 0) + 1
        if is_correct:
            mastery.quiz_score = (mastery.quiz_score or 0) + 1
            mastery.confidence = min(1.0, round(mastery.confidence * 0.6 + 0.4 * score + 0.1, 2))
            if mastery.status in ("unseen", "learning", "needs_revision") and mastery.confidence >= 0.65:
                mastery.status = "understood"
            mastery.next_review_at = now + timedelta(days=max(1, mastery.review_interval_days or 1))
        else:
            mastery.status = "needs_revision"
            if misunderstanding:
                ms = list(mastery.misunderstandings or [])
                ms.append(misunderstanding)
                mastery.misunderstandings = ms[-8:]
            mastery.next_review_at = now + timedelta(days=1)
        mastery.last_reviewed_at = now

    db.commit()

    return CheckpointEvaluateResponse(
        step_index=payload.step_index,
        is_correct=is_correct,
        score=score,
        feedback=feedback,
        identified_misunderstanding=misunderstanding,
        simpler_analogy=simpler_analogy,
        follow_up_hint=None if is_correct else hint,
        can_advance=is_correct,
        next_step_index=next_idx,
    )


@router.post("/api/lessons/{lesson_id}/complete")
def complete_lesson(
    lesson_id: str,
    payload: LessonCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    project = db.get(Project, lesson.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Lesson not found.")

    now = datetime.now(timezone.utc)
    lp = db.scalar(
        select(LearnerProgress).where(
            LearnerProgress.user_id == current_user.id,
            LearnerProgress.lesson_id == lesson.id,
        )
    )
    if lp is None:
        lp = LearnerProgress(
            user_id=current_user.id,
            project_id=project.id,
            lesson_id=lesson.id,
        )
        db.add(lp)

    lp.status = "completed"
    lp.difficulty_mode = payload.difficulty_mode
    lp.time_spent_seconds = (lp.time_spent_seconds or 0) + payload.time_spent_seconds
    lp.completed_at = now

    if lesson.concept_id:
        mastery = db.scalar(
            select(ConceptMastery).where(
                ConceptMastery.user_id == current_user.id,
                ConceptMastery.project_id == project.id,
                ConceptMastery.concept_id == lesson.concept_id,
            )
        )
        if mastery is None:
            mastery = ConceptMastery(
                user_id=current_user.id,
                project_id=project.id,
                concept_id=lesson.concept_id,
                status="understood",
                confidence=payload.confidence,
                last_reviewed_at=now,
            )
            db.add(mastery)
        else:
            mastery.confidence = max(mastery.confidence, payload.confidence)
            if mastery.status in ("unseen", "learning"):
                mastery.status = "understood"
            mastery.last_reviewed_at = now

    db.commit()
    return {
        "lesson_id": lesson.id,
        "status": "completed",
        "completed_at": now.isoformat(),
    }


# --- AI Tutor (JSON + SSE Streaming) ---

@router.post("/api/tutor/chat")
async def tutor_chat(
    payload: TutorChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.get(Project, payload.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Project not found.")

    result = run_teaching_workflow(
        db,
        user=current_user,
        project=project,
        user_message=payload.message,
        action_type=payload.action_type,
        lesson_id=payload.lesson_id,
        conversation_id=payload.conversation_id,
        difficulty_mode=payload.difficulty_mode,
        current_step_index=payload.current_step_index,
    )
    msg: Message = result["message"]

    if payload.stream:
        async def _event_stream():
            meta = {
                "type": "meta",
                "conversation_id": result["conversation_id"],
                "message_id": msg.id,
                "code_references": msg.code_references,
                "evaluation_scores": msg.evaluation_scores,
            }
            yield f"data: {json.dumps(meta)}\n\n"
            async for token in stream_llm_text(
                system_prompt=result["system_prompt"],
                user_prompt=result["user_prompt"],
                fallback_text=msg.content,
                user=None,  # stream the verified workflow output cleanly
            ):
                yield f"data: {json.dumps({'type': 'delta', 'content': token})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"

        return StreamingResponse(_event_stream(), media_type="text/event-stream")

    return TutorMessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        action_type=msg.action_type,
        code_references=msg.code_references or [],
        latency_ms=msg.latency_ms,
        token_usage=msg.token_usage or {},
        evaluation_scores=msg.evaluation_scores or {},
        created_at=msg.created_at,
    )


@router.get("/api/projects/{project_id}/conversations")
def list_conversations(
    lesson_id: str | None = Query(default=None),
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Conversation).where(
        Conversation.project_id == project.id,
        Conversation.user_id == current_user.id,
    )
    if lesson_id:
        stmt = stmt.where(Conversation.lesson_id == lesson_id)
    convs = db.scalars(stmt.order_by(Conversation.updated_at.desc()).limit(30)).all()
    out = []
    for c in convs:
        msgs = db.scalars(
            select(Message).where(Message.conversation_id == c.id).order_by(Message.created_at)
        ).all()
        out.append(
            {
                "id": c.id,
                "lesson_id": c.lesson_id,
                "title": c.title,
                "difficulty_mode": c.difficulty_mode,
                "updated_at": c.updated_at.isoformat(),
                "messages": [
                    {
                        "id": m.id,
                        "role": m.role,
                        "content": m.content,
                        "action_type": m.action_type,
                        "code_references": m.code_references or [],
                        "evaluation_scores": m.evaluation_scores or {},
                        "created_at": m.created_at.isoformat(),
                    }
                    for m in msgs
                ],
            }
        )
    return out


# --- Interactive Quizzes ---

@router.post("/api/lessons/{lesson_id}/quiz", response_model=list[QuizQuestionResponse])
def create_lesson_quiz(
    lesson_id: str,
    payload: QuizGenerateRequest = QuizGenerateRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuizQuestionResponse]:
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    project = db.get(Project, lesson.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Lesson not found.")

    questions = generate_lesson_quiz(
        db,
        project=project,
        lesson=lesson,
        user=current_user,
        difficulty=payload.difficulty,
        num_questions=payload.num_questions,
    )
    return [
        QuizQuestionResponse(
            id=q.id,
            project_id=q.project_id,
            lesson_id=q.lesson_id,
            concept_id=q.concept_id,
            question_type=q.question_type,
            difficulty=q.difficulty,
            prompt=q.prompt,
            code_snippet=q.code_snippet,
            options=q.options or [],
            source_reference=q.source_reference or {},
        )
        for q in questions
    ]


@router.get("/api/lessons/{lesson_id}/quiz", response_model=list[QuizQuestionResponse])
def list_lesson_quiz_questions(
    lesson_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuizQuestionResponse]:
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    project = db.get(Project, lesson.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Lesson not found.")

    questions = db.scalars(
        select(QuizQuestion).where(QuizQuestion.lesson_id == lesson.id).order_by(QuizQuestion.created_at.desc()).limit(10)
    ).all()
    return [
        QuizQuestionResponse(
            id=q.id,
            project_id=q.project_id,
            lesson_id=q.lesson_id,
            concept_id=q.concept_id,
            question_type=q.question_type,
            difficulty=q.difficulty,
            prompt=q.prompt,
            code_snippet=q.code_snippet,
            options=q.options or [],
            source_reference=q.source_reference or {},
        )
        for q in reversed(questions)
    ]


@router.post("/api/quizzes/{quiz_id}/submit", response_model=QuizAttemptResultResponse)
def submit_quiz_answer(
    quiz_id: str,
    payload: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptResultResponse:
    question = db.get(QuizQuestion, quiz_id)
    if not question:
        raise HTTPException(status_code=404, detail="Quiz question not found.")
    project = db.get(Project, question.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Quiz question not found.")

    res = run_assessment_workflow(
        db,
        user=current_user,
        project=project,
        question=question,
        user_answer=payload.answer,
    )
    return QuizAttemptResultResponse(**res)


# --- Project & Global Glossary ---

@router.get("/api/projects/{project_id}/glossary", response_model=list[GlossaryEntryResponse])
def get_project_glossary(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GlossaryEntryResponse]:
    stmt = select(GlossaryEntry).where(GlossaryEntry.project_id == project.id)
    if category:
        stmt = stmt.where(GlossaryEntry.category == category)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                GlossaryEntry.term.ilike(like),
                GlossaryEntry.beginner_definition.ilike(like),
                GlossaryEntry.technical_definition.ilike(like),
            )
        )
    entries = db.scalars(stmt.order_by(GlossaryEntry.term)).all()
    bookmarked_ids = set(
        db.scalars(
            select(Bookmark.item_id).where(
                Bookmark.user_id == current_user.id,
                Bookmark.project_id == project.id,
                Bookmark.item_type == "glossary",
            )
        ).all()
    )
    dom_intel = ((project.architecture_summary or {}).get("system_model") or {}).get("domain_intelligence") or {}
    dom_industry = (dom_intel.get("industry") or {}).get("primary_domain")
    dom_by_slug = {str(c.get("slug", "")).lower(): c for c in (dom_intel.get("concepts") or [])}
    dom_by_term = {str(c.get("term", "")).lower(): c for c in (dom_intel.get("concepts") or [])}

    results: list[GlossaryEntryResponse] = []
    for e in entries:
        dc = dom_by_slug.get(e.slug.lower()) or dom_by_term.get(e.term.lower()) or {}
        results.append(
            GlossaryEntryResponse(
                id=e.id,
                project_id=e.project_id,
                concept_id=e.concept_id,
                term=e.term,
                slug=e.slug,
                category=e.category,
                domain=dc.get("domain") or dom_industry,
                definition_source=dc.get("definition_source"),
                real_world_meaning=dc.get("real_world_meaning") or e.beginner_definition,
                why_it_exists=dc.get("why_it_exists"),
                who_uses_it=dc.get("who_uses_it"),
                business_operations=dc.get("business_operations"),
                project_specific_meaning=dc.get("project_specific_meaning"),
                application_representation=dc.get("application_representation") or e.technical_definition,
                beginner_definition=e.beginner_definition,
                technical_definition=e.technical_definition,
                practical_example=e.practical_example,
                code_references=e.code_references or dc.get("implementation_references") or [],
                related_terms=e.related_terms or dc.get("related_concepts") or [],
                concept_to_code_chain=dc.get("concept_to_code_chain"),
                sources=dc.get("sources") or (dc.get("industry_knowledge") or {}).get("sources") or [],
                retrieved_at=dc.get("retrieved_at") or (dc.get("industry_knowledge") or {}).get("retrieved_at"),
                cache_status=dc.get("cache_status") or (dc.get("industry_knowledge") or {}).get("cache_status"),
                engineering_interpretation=dc.get("engineering_interpretation"),
                ambiguity_note=dc.get("ambiguity_note"),
                assumptions_to_confirm=dc.get("assumptions_to_confirm") or [],
                is_bookmarked=e.id in bookmarked_ids,
            )
        )
    return results


@router.get("/api/glossary")
def list_global_glossary(
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    user_projects = {
        p.id: p.name
        for p in db.scalars(select(Project).where(Project.user_id == current_user.id)).all()
    }
    if not user_projects:
        return []
    stmt = select(GlossaryEntry).where(GlossaryEntry.project_id.in_(list(user_projects.keys())))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(GlossaryEntry.term.ilike(like), GlossaryEntry.beginner_definition.ilike(like))
        )
    entries = db.scalars(stmt.order_by(GlossaryEntry.term).limit(150)).all()
    return [
        {
            "id": e.id,
            "project_id": e.project_id,
            "project_name": user_projects.get(e.project_id, ""),
            "term": e.term,
            "category": e.category,
            "beginner_definition": e.beginner_definition,
            "technical_definition": e.technical_definition,
            "practical_example": e.practical_example,
            "code_references": e.code_references or [],
        }
        for e in entries
    ]


# --- Learner Progress, Spaced Repetition & Dashboard ---

@router.get("/api/projects/{project_id}/progress")
def get_project_progress(
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lessons = db.scalars(select(Lesson).where(Lesson.project_id == project.id).order_by(Lesson.level, Lesson.order_index)).all()
    progress_rows = db.scalars(
        select(LearnerProgress).where(
            LearnerProgress.project_id == project.id,
            LearnerProgress.user_id == current_user.id,
        )
    ).all()
    prog_by_lesson = {p.lesson_id: p for p in progress_rows}

    completed = [l for l in lessons if prog_by_lesson.get(l.id) and prog_by_lesson[l.id].status == "completed"]
    next_lesson = next((l for l in lessons if not prog_by_lesson.get(l.id) or prog_by_lesson[l.id].status != "completed"), None)

    concepts = {
        c.id: c for c in db.scalars(select(Concept).where(Concept.project_id == project.id)).all()
    }
    masteries = db.scalars(
        select(ConceptMastery).where(
            ConceptMastery.project_id == project.id,
            ConceptMastery.user_id == current_user.id,
        )
    ).all()

    now = datetime.now(timezone.utc)
    needs_revision = []
    mastery_list = []
    for m in masteries:
        c = concepts.get(m.concept_id)
        item = {
            "project_id": project.id,
            "user_id": current_user.id,
            "concept_id": m.concept_id,
            "concept": c.slug if c else m.concept_id,
            "concept_name": c.name if c else m.concept_id,
            "status": m.status,
            "confidence": m.confidence,
            "quiz_score": m.quiz_score,
            "total_questions": m.total_questions,
            "misunderstandings": m.misunderstandings or [],
            "next_review_at": m.next_review_at.isoformat() if m.next_review_at else None,
            "last_reviewed_at": m.last_reviewed_at.isoformat() if m.last_reviewed_at else None,
        }
        mastery_list.append(item)
        if m.status == "needs_revision" or (m.next_review_at and m.next_review_at <= now):
            needs_revision.append(item)

    attempts = db.scalars(
        select(QuizAttempt).where(
            QuizAttempt.project_id == project.id,
            QuizAttempt.user_id == current_user.id,
        )
    ).all()
    correct_attempts = sum(1 for a in attempts if a.is_correct)

    return {
        "project_id": project.id,
        "total_lessons": len(lessons),
        "completed_lessons": len(completed),
        "completion_percent": round((len(completed) / len(lessons)) * 100, 1) if lessons else 0.0,
        "next_lesson": (
            {"id": next_lesson.id, "title": next_lesson.title, "level": next_lesson.level}
            if next_lesson
            else None
        ),
        "quiz_accuracy": round((correct_attempts / len(attempts)) * 100, 1) if attempts else 0.0,
        "total_quiz_attempts": len(attempts),
        "concept_mastery": mastery_list,
        "needs_revision": needs_revision,
    }


@router.get("/api/dashboard")
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    projects = db.scalars(
        select(Project).where(Project.user_id == current_user.id).order_by(Project.updated_at.desc())
    ).all()
    project_map = {p.id: p for p in projects}

    total_lessons = 0
    total_completed = 0
    continue_learning = None
    active_projects = []

    for p in projects:
        l_list = db.scalars(select(Lesson).where(Lesson.project_id == p.id).order_by(Lesson.level, Lesson.order_index)).all()
        done_ids = set(
            db.scalars(
                select(LearnerProgress.lesson_id).where(
                    LearnerProgress.project_id == p.id,
                    LearnerProgress.user_id == current_user.id,
                    LearnerProgress.status == "completed",
                )
            ).all()
        )
        total_lessons += len(l_list)
        total_completed += len(done_ids)
        pct = round((len(done_ids) / len(l_list)) * 100, 1) if l_list else 0.0

        next_l = next((l for l in l_list if l.id not in done_ids), None)
        if continue_learning is None and next_l is not None and p.status == "ready":
            continue_learning = {
                "project_id": p.id,
                "project_name": p.name,
                "lesson_id": next_l.id,
                "lesson_title": next_l.title,
                "level": next_l.level,
                "chapter_title": next_l.chapter_title,
                "progress_percent": pct,
            }

        active_projects.append(
            {
                "id": p.id,
                "name": p.name,
                "source_type": p.source_type,
                "status": p.status,
                "total_lessons": len(l_list),
                "completed_lessons": len(done_ids),
                "progress_percent": pct,
                "last_indexed_at": p.last_indexed_at.isoformat() if p.last_indexed_at else None,
            }
        )

    # Concepts needing revision across all projects
    now = datetime.now(timezone.utc)
    rev_rows = db.scalars(
        select(ConceptMastery).where(
            ConceptMastery.user_id == current_user.id,
            or_(
                ConceptMastery.status == "needs_revision",
                ConceptMastery.next_review_at <= now,
            ),
        ).limit(10)
    ).all()
    concepts_needing_revision = []
    for m in rev_rows:
        c = db.get(Concept, m.concept_id)
        p = project_map.get(m.project_id)
        if c and p:
            concepts_needing_revision.append(
                {
                    "project_id": p.id,
                    "project_name": p.name,
                    "concept_id": c.id,
                    "concept_name": c.name,
                    "confidence": m.confidence,
                    "status": m.status,
                    "quiz_score": m.quiz_score,
                    "total_questions": m.total_questions,
                }
            )

    recent_repos = db.scalars(
        select(Repository)
        .where(Repository.project_id.in_(list(project_map.keys())))
        .order_by(Repository.created_at.desc())
        .limit(8)
    ).all() if project_map else []

    recent_progress = db.scalars(
        select(LearnerProgress)
        .where(LearnerProgress.user_id == current_user.id)
        .order_by(LearnerProgress.updated_at.desc())
        .limit(8)
    ).all()
    recent_activity = []
    for pr in recent_progress:
        l = db.get(Lesson, pr.lesson_id)
        p = project_map.get(pr.project_id)
        if l and p:
            recent_activity.append(
                {
                    "type": "lesson",
                    "project_id": p.id,
                    "project_name": p.name,
                    "lesson_id": l.id,
                    "title": l.title,
                    "status": pr.status,
                    "updated_at": pr.updated_at.isoformat(),
                }
            )

    return {
        "overall_progress_percent": round((total_completed / total_lessons) * 100, 1) if total_lessons else 0.0,
        "total_projects": len(projects),
        "total_lessons": total_lessons,
        "completed_lessons": total_completed,
        "continue_learning": continue_learning,
        "active_projects": active_projects,
        "concepts_needing_revision": concepts_needing_revision,
        "recent_activity": recent_activity,
        "recently_connected_repositories": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "name": r.name,
                "primary_language": r.primary_language,
                "current_branch": r.current_branch,
                "file_count": r.file_count,
            }
            for r in recent_repos
        ],
    }


# --- Learn My Changes (Branch Comparison) ---

@router.get("/api/projects/{project_id}/branches/refs")
def get_project_branch_refs(
    repository_id: str | None = Query(default=None),
    project: Project = Depends(get_user_project),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Repository).where(Repository.project_id == project.id, Repository.is_excluded.is_(False))
    if repository_id:
        stmt = stmt.where(Repository.id == repository_id)
    repos = db.scalars(stmt).all()
    out = []
    for r in repos:
        refs = list_local_git_refs(r.local_path) if r.local_path else []
        out.append(
            {
                "repository_id": r.id,
                "name": r.name,
                "current_branch": r.current_branch,
                "commit_sha": r.commit_sha,
                "refs": refs,
            }
        )
    return {"repositories": out}


@router.post("/api/projects/{project_id}/branches/compare")
def compare_branches(
    payload: BranchCompareRequest,
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    repo = (
        db.get(Repository, payload.repository_id)
        if payload.repository_id
        else db.scalar(
            select(Repository).where(Repository.project_id == project.id, Repository.is_excluded.is_(False))
        )
    )
    if not repo or repo.project_id != project.id:
        raise HTTPException(status_code=404, detail="Repository not found for comparison.")

    try:
        comp = run_branch_analysis_workflow(
            db,
            user=current_user,
            project=project,
            repo=repo,
            base_ref=payload.base_ref,
            head_ref=payload.head_ref,
        )
    except (ValueError, GitHubError) as exc:
        raise HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))

    return {
        "id": comp.id,
        "project_id": comp.project_id,
        "repository_id": comp.repository_id,
        "repository_name": repo.name,
        "base_ref": comp.base_ref,
        "head_ref": comp.head_ref,
        "diff_summary": comp.diff_summary,
        "changed_symbols": comp.changed_symbols,
        "mini_course": comp.mini_course,
        "created_at": comp.created_at.isoformat(),
    }


@router.get("/api/projects/{project_id}/branches/comparisons")
def list_branch_comparisons(
    project: Project = Depends(get_user_project),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    comps = db.scalars(
        select(BranchComparison)
        .where(BranchComparison.project_id == project.id, BranchComparison.user_id == current_user.id)
        .order_by(BranchComparison.created_at.desc())
        .limit(20)
    ).all()
    return [
        {
            "id": c.id,
            "repository_id": c.repository_id,
            "base_ref": c.base_ref,
            "head_ref": c.head_ref,
            "diff_summary": c.diff_summary,
            "changed_symbols": c.changed_symbols,
            "mini_course": c.mini_course,
            "created_at": c.created_at.isoformat(),
        }
        for c in comps
    ]


# --- Bookmarks, Learning History & Observability ---

@router.get("/api/bookmarks")
def list_bookmarks(
    project_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Bookmark).where(Bookmark.user_id == current_user.id)
    if project_id:
        stmt = stmt.where(Bookmark.project_id == project_id)
    rows = db.scalars(stmt.order_by(Bookmark.created_at.desc())).all()
    return [
        {
            "id": b.id,
            "project_id": b.project_id,
            "item_type": b.item_type,
            "item_id": b.item_id,
            "title": b.title,
            "notes": b.notes,
            "created_at": b.created_at.isoformat(),
        }
        for b in rows
    ]


@router.post("/api/bookmarks", status_code=status.HTTP_201_CREATED)
def create_bookmark(
    payload: BookmarkCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    existing = db.scalar(
        select(Bookmark).where(
            Bookmark.user_id == current_user.id,
            Bookmark.project_id == payload.project_id,
            Bookmark.item_type == payload.item_type,
            Bookmark.item_id == payload.item_id,
        )
    )
    if existing:
        return {"id": existing.id, "title": existing.title, "already_existed": True}
    bm = Bookmark(
        user_id=current_user.id,
        project_id=payload.project_id,
        item_type=payload.item_type,
        item_id=payload.item_id,
        title=payload.title,
        notes=payload.notes,
    )
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return {"id": bm.id, "title": bm.title, "item_type": bm.item_type, "item_id": bm.item_id}


@router.delete("/api/bookmarks/{bookmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark(
    bookmark_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    bm = db.get(Bookmark, bookmark_id)
    if not bm or bm.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Bookmark not found.")
    db.delete(bm)
    db.commit()


@router.get("/api/history")
def get_learning_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    projects = {p.id: p.name for p in db.scalars(select(Project).where(Project.user_id == current_user.id)).all()}
    lessons_progress = db.scalars(
        select(LearnerProgress)
        .where(LearnerProgress.user_id == current_user.id)
        .order_by(LearnerProgress.updated_at.desc())
        .limit(40)
    ).all()
    quiz_attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc())
        .limit(40)
    ).all()
    conversations = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(20)
    ).all()

    return {
        "lessons": [
            {
                "lesson_id": lp.lesson_id,
                "project_id": lp.project_id,
                "project_name": projects.get(lp.project_id, ""),
                "lesson_title": (db.get(Lesson, lp.lesson_id).title if db.get(Lesson, lp.lesson_id) else ""),
                "status": lp.status,
                "difficulty_mode": lp.difficulty_mode,
                "updated_at": lp.updated_at.isoformat(),
            }
            for lp in lessons_progress
        ],
        "quizzes": [
            {
                "attempt_id": qa.id,
                "project_id": qa.project_id,
                "project_name": projects.get(qa.project_id, ""),
                "is_correct": qa.is_correct,
                "score": qa.score,
                "feedback": qa.feedback,
                "created_at": qa.created_at.isoformat(),
            }
            for qa in quiz_attempts
        ],
        "conversations": [
            {
                "id": c.id,
                "project_id": c.project_id,
                "project_name": projects.get(c.project_id, ""),
                "title": c.title,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in conversations
        ],
    }


@router.get("/api/observability/metrics")
def get_observability_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    logs = db.scalars(
        select(LLMCallLog)
        .where(LLMCallLog.user_id == current_user.id)
        .order_by(LLMCallLog.created_at.desc())
        .limit(100)
    ).all()
    total_calls = len(logs)
    total_tokens = sum(l.total_tokens for l in logs)
    total_cost = round(sum(l.cost_usd for l in logs), 6)
    avg_latency = round(sum(l.latency_ms for l in logs) / total_calls, 2) if total_calls else 0.0
    error_count = sum(1 for l in logs if l.status != "success")
    return {
        "total_llm_calls": total_calls,
        "total_tokens": total_tokens,
        "total_cost_usd": total_cost,
        "avg_latency_ms": avg_latency,
        "error_count": error_count,
    }
