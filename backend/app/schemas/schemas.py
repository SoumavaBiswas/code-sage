"""Pydantic schemas for CodeSage API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


# --- Auth & User ---

class UserRegister(BaseModel):
    email: EmailStr
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class ExperienceProfileUpdate(BaseModel):
    experience_level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    years_experience: int = Field(default=0, ge=0, le=60)
    known_languages: list[str] = Field(default_factory=list)
    familiar_frameworks: list[str] = Field(default_factory=list)
    database_experience: Literal["none", "basic", "intermediate", "advanced"] = "none"
    distributed_systems_experience: Literal["none", "basic", "intermediate", "advanced"] = "none"
    stack_familiarity: dict[str, str] = Field(default_factory=dict)
    default_difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    onboarding_completed: bool = True


class UserSettingsUpdate(BaseModel):
    full_name: str | None = None
    default_difficulty: Literal["beginner", "intermediate", "advanced"] | None = None
    preferred_llm_model: str | None = None
    llm_provider: str | None = None
    llm_api_key: str | None = None
    github_token: str | None = None


class UserResponse(BaseModel):
    id: str
    email: str
    username: str
    full_name: str | None = None
    avatar_url: str | None = None
    github_username: str | None = None
    has_github_token: bool = False
    has_llm_api_key: bool = False
    preferred_llm_model: str | None = None
    llm_provider: str | None = None
    default_difficulty: str = "beginner"
    experience_profile: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Projects & Repositories ---

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_type: Literal["github_repo", "github_org", "local_workspace"]
    source_url: str | None = None
    branch: str | None = None
    selected_repos: list[str] = Field(default_factory=list)
    local_path: str | None = None
    excluded_repos: list[str] = Field(default_factory=list)
    auto_index: bool = True


class RepositoryAddRequest(BaseModel):
    url: str | None = None
    local_path: str | None = None
    branch: str | None = None
    name: str | None = None
    is_excluded: bool = False


class RepositoryUpdateRequest(BaseModel):
    is_excluded: bool | None = None
    current_branch: str | None = None


class RepositoryResponse(BaseModel):
    id: str
    project_id: str
    name: str
    full_name: str | None = None
    url: str | None = None
    local_path: str | None = None
    default_branch: str | None = None
    current_branch: str | None = None
    commit_sha: str | None = None
    remote_origin: str | None = None
    is_private: bool = False
    is_submodule: bool = False
    is_excluded: bool = False
    primary_language: str | None = None
    languages: dict[str, int] = Field(default_factory=dict)
    frameworks: list[str] = Field(default_factory=list)
    file_count: int = 0
    line_count: int = 0
    last_indexed_at: datetime | None = None

    model_config = {"from_attributes": True}


class ProjectResponse(BaseModel):
    id: str
    user_id: str
    name: str
    description: str | None = None
    source_type: str
    source_url: str | None = None
    local_path: str | None = None
    default_branch: str | None = None
    status: str
    index_stage: str | None = None
    index_progress: int = 0
    index_error: str | None = None
    architecture_summary: dict[str, Any] = Field(default_factory=dict)
    tech_stack: dict[str, Any] = Field(default_factory=dict)
    version: int = 1
    last_indexed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    repositories: list[RepositoryResponse] = Field(default_factory=list)
    lesson_count: int = 0
    completed_lesson_count: int = 0
    entity_count: int = 0

    model_config = {"from_attributes": True}


class IndexStatusResponse(BaseModel):
    project_id: str
    status: str
    stage: str | None = None
    progress: int = 0
    error: str | None = None
    last_indexed_at: datetime | None = None
    stats: dict[str, Any] = Field(default_factory=dict)


# --- GitHub Discovery & Local Workspace ---

class GitHubRepoInspectRequest(BaseModel):
    url: str


class GitHubOrgInspectRequest(BaseModel):
    org: str


class LocalWorkspaceScanRequest(BaseModel):
    path: str
    max_depth: int = Field(default=4, ge=1, le=8)


class LocalDirectoryBrowseRequest(BaseModel):
    path: str | None = None


# --- Course & Lessons ---

class LessonSummaryResponse(BaseModel):
    id: str
    course_id: str
    project_id: str
    concept_id: str | None = None
    level: int
    chapter_title: str
    order_index: int
    title: str
    learning_objective: str
    difficulty: str
    estimated_minutes: int
    prerequisites: list[str] = Field(default_factory=list)
    relevant_files: list[str] = Field(default_factory=list)
    relevant_symbols: list[str] = Field(default_factory=list)
    is_outdated: bool = False
    outdated_reason: str | None = None
    learner_status: str = "not_started"
    completed_at: datetime | None = None


class LessonDetailResponse(LessonSummaryResponse):
    content_json: dict[str, Any] = Field(default_factory=dict)
    knowledge_checks: list[dict[str, Any]] = Field(default_factory=list)
    completion_criteria: str = ""
    version: int = 1
    last_section_index: int = 0
    code_snippets: list[dict[str, Any]] = Field(default_factory=list)


class LessonProgressUpdateRequest(BaseModel):
    last_section_index: int = Field(ge=0, le=50)
    time_spent_seconds: int = Field(default=15, ge=0)


class CheckpointSubmitRequest(BaseModel):
    step_index: int = Field(ge=0, le=50)
    answer: str = Field(min_length=1, max_length=4000)


class CheckpointEvaluateResponse(BaseModel):
    step_index: int
    is_correct: bool
    score: float
    feedback: str
    identified_misunderstanding: str | None = None
    simpler_analogy: str | None = None
    follow_up_hint: str | None = None
    can_advance: bool = True
    next_step_index: int = 0


class CourseResponse(BaseModel):
    id: str
    project_id: str
    title: str
    subtitle: str | None = None
    overview: str | None = None
    architecture_diagram_mermaid: str | None = None
    total_lessons: int = 0
    estimated_minutes: int = 0
    generated_from_commit: str | None = None
    version: int = 1
    lessons: list[LessonSummaryResponse] = Field(default_factory=list)
    concept_graph: dict[str, Any] = Field(default_factory=dict)


class LessonCompleteRequest(BaseModel):
    difficulty_mode: Literal["beginner", "intermediate", "advanced"] = "beginner"
    time_spent_seconds: int = Field(default=60, ge=0)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


# --- Tutor ---

class TutorChatRequest(BaseModel):
    project_id: str
    lesson_id: str | None = None
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)
    action_type: Literal[
        "question",
        "explain_simpler",
        "another_example",
        "explain_technical",
        "show_code",
        "line_by_line",
        "why_chosen",
        "what_if_fails",
        "analogy",
        "ask_question",
        "confused",
        "trace_flow",
        "where_to_debug",
        "change_impact",
        "show_diagram",
        "connect_previous",
        "why_tech_chosen",
        "tech_alternatives",
        "what_to_improve",
        "where_to_change",
        "explain_domain",
    ] = "question"
    current_step_index: int | None = None
    difficulty_mode: Literal["beginner", "intermediate", "advanced"] | None = None
    stream: bool = False


class TutorMessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    action_type: str | None = None
    code_references: list[dict[str, Any]] = Field(default_factory=list)
    latency_ms: float | None = None
    token_usage: dict[str, Any] = Field(default_factory=dict)
    evaluation_scores: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


# --- Quizzes ---

class QuizGenerateRequest(BaseModel):
    difficulty: Literal["beginner", "intermediate", "advanced"] | None = None
    num_questions: int = Field(default=4, ge=1, le=10)
    question_types: list[str] = Field(default_factory=list)


class QuizSubmitRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=5000)


class QuizQuestionResponse(BaseModel):
    id: str
    project_id: str
    lesson_id: str
    concept_id: str | None = None
    question_type: str
    difficulty: str
    prompt: str
    code_snippet: str | None = None
    options: list[str] = Field(default_factory=list)
    source_reference: dict[str, Any] = Field(default_factory=dict)


class QuizAttemptResultResponse(BaseModel):
    attempt_id: str
    quiz_question_id: str
    is_correct: bool
    score: float
    correct_answer: str
    explanation: str
    feedback: str
    identified_misunderstanding: str | None = None
    simpler_example: str | None = None
    updated_mastery: dict[str, Any] = Field(default_factory=dict)
    next_recommendation: str


# --- Glossary, Bookmarks & Branch Compare ---

class GlossaryEntryResponse(BaseModel):
    id: str
    project_id: str
    concept_id: str | None = None
    term: str
    slug: str
    category: str
    domain: str | None = None
    definition_source: str | None = None
    real_world_meaning: str | None = None
    why_it_exists: str | None = None
    who_uses_it: str | None = None
    business_operations: str | None = None
    project_specific_meaning: str | None = None
    application_representation: str | None = None
    beginner_definition: str
    technical_definition: str
    practical_example: str
    code_references: list[dict[str, Any]] = Field(default_factory=list)
    related_terms: list[str] = Field(default_factory=list)
    concept_to_code_chain: dict[str, Any] | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    retrieved_at: str | None = None
    cache_status: str | None = None
    engineering_interpretation: str | None = None
    ambiguity_note: str | None = None
    assumptions_to_confirm: list[str] = Field(default_factory=list)
    is_bookmarked: bool = False


class BookmarkCreateRequest(BaseModel):
    project_id: str
    item_type: Literal["lesson", "glossary", "code_entity", "file"]
    item_id: str
    title: str
    notes: str | None = None


class BranchCompareRequest(BaseModel):
    repository_id: str | None = None
    base_ref: str = Field(min_length=1, max_length=160)
    head_ref: str = Field(min_length=1, max_length=160)
