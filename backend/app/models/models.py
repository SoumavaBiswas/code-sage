"""Normalized PostgreSQL + pgvector schema for CodeSage."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # GitHub OAuth
    github_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)
    github_username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    encrypted_github_token: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Adaptive learner profile (onboarding assessment)
    experience_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: {
            "experience_level": "beginner",
            "years_experience": 0,
            "known_languages": [],
            "familiar_frameworks": [],
            "database_experience": "none",
            "distributed_systems_experience": "none",
            "onboarding_completed": False,
        },
        nullable=False,
    )
    default_difficulty: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)

    # Optional user-supplied LLM configuration (encrypted at rest)
    preferred_llm_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    encrypted_llm_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    projects: Mapped[list[Project]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # github_repo | github_org | local_workspace
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    default_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="created", index=True, nullable=False)
    # created | indexing | ready | error
    index_stage: Mapped[str | None] = mapped_column(String(100), nullable=True)
    index_progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    index_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    architecture_summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    tech_stack: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    owner: Mapped[User] = relationship(back_populates="projects")
    repositories: Mapped[list[Repository]] = relationship(back_populates="project", cascade="all, delete-orphan")
    workspace_config: Mapped[WorkspaceConfiguration | None] = relationship(
        back_populates="project", cascade="all, delete-orphan", uselist=False
    )
    courses: Mapped[list[Course]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (
        Index("ix_repositories_project_name", "project_id", "name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    default_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    current_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    remote_origin: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_submodule: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_excluded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    parent_repo_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="SET NULL"), nullable=True)

    primary_language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    languages: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict, nullable=False)
    frameworks: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    file_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="repositories")


class WorkspaceConfiguration(Base):
    __tablename__ = "workspace_configurations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    root_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    excluded_repos: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    ignore_patterns: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    agent_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    scan_manifest: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="workspace_config")


class CodeEntity(Base):
    __tablename__ = "code_entities"
    __table_args__ = (
        Index("ix_code_entities_project_type", "project_id", "entity_type"),
        Index("ix_code_entities_repo_file", "repository_id", "file_path"),
        Index("ix_code_entities_name", "project_id", "name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    repository_id: Mapped[str] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)

    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # module | class | function | method | endpoint | model | worker | event_producer | event_consumer | config | test | entrypoint | integration
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    qualified_name: Mapped[str] = mapped_column(String(500), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    language: Mapped[str] = mapped_column(String(40), nullable=False)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    docstring: Mapped[str | None] = mapped_column(Text, nullable=True)
    decorators: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    complexity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class CodeRelationship(Base):
    __tablename__ = "code_relationships"
    __table_args__ = (
        Index("ix_code_rel_project_type", "project_id", "relationship_type"),
        Index("ix_code_rel_source", "source_entity_id"),
        Index("ix_code_rel_target", "target_entity_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    source_entity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=True)
    target_entity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=True)
    source_repo_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=True)
    target_repo_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=True)

    source_name: Mapped[str] = mapped_column(String(300), nullable=False)
    target_name: Mapped[str] = mapped_column(String(300), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(48), nullable=False)
    # calls | imports | inherits | api_invokes | consumes_event | produces_event | references_model | repo_depends_on | service_communicates
    is_inferred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    evidence_file: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    evidence_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class CodeChunk(Base):
    __tablename__ = "code_chunks"
    __table_args__ = (
        Index("ix_code_chunks_project_file", "project_id", "file_path"),
        Index("ix_code_chunks_repo_hash", "repository_id", "content_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    repository_id: Mapped[str] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("code_entities.id", ondelete="SET NULL"), nullable=True)

    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    language: Mapped[str] = mapped_column(String(40), nullable=False)
    symbol_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(settings.EMBEDDING_DIM), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class Course(Base):
    __tablename__ = "courses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    architecture_diagram_mermaid: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_lessons: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generated_from_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="courses")
    lessons: Mapped[list[Lesson]] = relationship(back_populates="course", cascade="all, delete-orphan")


class Concept(Base):
    __tablename__ = "concepts"
    __table_args__ = (
        UniqueConstraint("project_id", "slug", name="uq_concepts_project_slug"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="architecture", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    importance_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    related_files: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    related_symbols: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class ConceptPrerequisite(Base):
    __tablename__ = "concept_prerequisites"
    __table_args__ = (
        UniqueConstraint("concept_id", "prerequisite_concept_id", name="uq_concept_prereq"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    concept_id: Mapped[str] = mapped_column(String(36), ForeignKey("concepts.id", ondelete="CASCADE"), index=True, nullable=False)
    prerequisite_concept_id: Mapped[str] = mapped_column(String(36), ForeignKey("concepts.id", ondelete="CASCADE"), index=True, nullable=False)
    strength: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        Index("ix_lessons_course_order", "course_id", "level", "order_index"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_id: Mapped[str] = mapped_column(String(36), ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    concept_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("concepts.id", ondelete="SET NULL"), index=True, nullable=True)

    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # 1..4
    chapter_title: Mapped[str] = mapped_column(String(200), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    learning_objective: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)

    prerequisites: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    relevant_files: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    relevant_symbols: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    knowledge_checks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    completion_criteria: Mapped[str] = mapped_column(Text, default="Understand core concepts and pass the knowledge check.", nullable=False)

    is_outdated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    outdated_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    course: Mapped[Course] = relationship(back_populates="lessons")


class LearnerProgress(Base):
    __tablename__ = "learner_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "lesson_id", name="uq_learner_progress_user_lesson"),
        Index("ix_learner_progress_user_project", "user_id", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[str] = mapped_column(String(36), ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False)

    status: Mapped[str] = mapped_column(String(24), default="not_started", nullable=False)
    # not_started | in_progress | completed
    difficulty_mode: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    time_spent_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_section_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class ConceptMastery(Base):
    __tablename__ = "concept_mastery"
    __table_args__ = (
        UniqueConstraint("user_id", "project_id", "concept_id", name="uq_concept_mastery_user_proj_concept"),
        Index("ix_concept_mastery_review", "user_id", "next_review_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    concept_id: Mapped[str] = mapped_column(String(36), ForeignKey("concepts.id", ondelete="CASCADE"), index=True, nullable=False)

    status: Mapped[str] = mapped_column(String(24), default="unseen", nullable=False)
    # unseen | learning | needs_revision | understood | mastered
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    quiz_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    misunderstandings: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    # Spaced repetition (SM-2)
    review_interval_days: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_user_project", "user_id", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300), default="Tutor Session", nullable=False)
    difficulty_mode: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    messages: Mapped[list[Message]] = relationship(back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    action_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    code_references: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    token_usage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evaluation_scores: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class GlossaryEntry(Base):
    __tablename__ = "glossary_entries"
    __table_args__ = (
        UniqueConstraint("project_id", "slug", name="uq_glossary_project_slug"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    concept_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)

    term: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    beginner_definition: Mapped[str] = mapped_column(Text, nullable=False)
    technical_definition: Mapped[str] = mapped_column(Text, nullable=False)
    practical_example: Mapped[str] = mapped_column(Text, nullable=False)
    code_references: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    related_terms: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    __table_args__ = (
        Index("ix_quiz_questions_lesson", "lesson_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[str] = mapped_column(String(36), ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False)
    concept_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)

    question_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # mcq | true_false | explain | predict_output | identify_function | code_snippet | debug | execution_flow
    difficulty: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    code_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    options: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    correct_answer: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        Index("ix_quiz_attempts_user_project", "user_id", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[str] = mapped_column(String(36), ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False)
    quiz_question_id: Mapped[str] = mapped_column(String(36), ForeignKey("quiz_questions.id", ondelete="CASCADE"), index=True, nullable=False)

    user_answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    feedback: Mapped[str] = mapped_column(Text, nullable=False)
    identified_misunderstanding: Mapped[str | None] = mapped_column(Text, nullable=True)
    simpler_example: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class Bookmark(Base):
    __tablename__ = "bookmarks"
    __table_args__ = (
        UniqueConstraint("user_id", "project_id", "item_type", "item_id", name="uq_bookmark_unique"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    item_type: Mapped[str] = mapped_column(String(32), nullable=False)  # lesson | glossary | code_entity | file
    item_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class IndexedCommit(Base):
    __tablename__ = "indexed_commits"
    __table_args__ = (
        Index("ix_indexed_commits_repo_sha", "repository_id", "commit_sha"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    repository_id: Mapped[str] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    branch: Mapped[str] = mapped_column(String(120), nullable=False)
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    files_added: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    files_modified: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    files_deleted: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    symbols_changed: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    affected_lessons: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BranchComparison(Base):
    __tablename__ = "branch_comparisons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    repository_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("repositories.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    base_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    head_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    diff_summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    changed_symbols: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    mini_course: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)



class LLMCallLog(Base):
    __tablename__ = "llm_call_logs"
    __table_args__ = (
        Index("ix_llm_call_logs_project_created", "project_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    workflow_name: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    eval_faithfulness: Mapped[float | None] = mapped_column(Float, nullable=True)
    eval_clarity: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

class DomainKnowledgeEntry(Base):
    """Shared, persistent, source-backed Industry Knowledge Base cache.

    Stored separately from repository technical knowledge so researched industry definitions,
    real-world business workflows, and verified external sources can be reused across projects
    in the same industry without repeating web searches.
    """

    __tablename__ = "domain_knowledge_entries"
    __table_args__ = (
        UniqueConstraint("industry_slug", "concept_slug", name="uq_domain_kb_industry_concept"),
        Index("ix_domain_kb_industry", "industry_slug"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    industry_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    industry_name: Mapped[str] = mapped_column(String(160), nullable=False)
    subdomain: Mapped[str | None] = mapped_column(String(160), nullable=True)
    geography: Mapped[str | None] = mapped_column(String(80), nullable=True)

    concept_name: Mapped[str] = mapped_column(String(200), nullable=False)
    concept_slug: Mapped[str] = mapped_column(String(200), nullable=False)
    entry_kind: Mapped[str] = mapped_column(String(32), default="concept", nullable=False)  # concept | industry_overview | workflow

    real_world_definition: Mapped[str] = mapped_column(Text, nullable=False)
    practical_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    real_world_workflow: Mapped[str] = mapped_column(Text, default="", nullable=False)
    why_it_exists: Mapped[str] = mapped_column(Text, default="", nullable=False)
    who_uses_it: Mapped[str] = mapped_column(Text, default="", nullable=False)
    related_concepts: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    research_queries: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    research_provider: Mapped[str] = mapped_column(String(64), default="web_research", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.7, nullable=False)
    evidence_classification: Mapped[str] = mapped_column(String(48), default="externally_researched", nullable=False)

    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class ProjectDomainConcept(Base):
    """Project-specific domain mapping connecting shared Industry Knowledge to THIS codebase.

    Explicitly separates:
    - Industry Knowledge (via domain_knowledge_entry_id + researched sources)
    - Project Knowledge (project_interpretation, application_representation, implemented_vs_unimplemented)
    - Engineering Interpretation (architectural implications & improvement opportunities)
    """

    __tablename__ = "project_domain_concepts"
    __table_args__ = (
        UniqueConstraint("project_id", "concept_slug", name="uq_proj_domain_concept"),
        Index("ix_proj_domain_project", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    domain_knowledge_entry_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("domain_knowledge_entries.id", ondelete="SET NULL"), nullable=True
    )

    concept_name: Mapped[str] = mapped_column(String(200), nullable=False)
    concept_slug: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str] = mapped_column(String(160), nullable=False)
    subdomain: Mapped[str | None] = mapped_column(String(160), nullable=True)

    project_interpretation: Mapped[str] = mapped_column(Text, nullable=False)
    application_representation: Mapped[str] = mapped_column(Text, nullable=False)
    implemented_workflow_parts: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    unimplemented_industry_parts: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    engineering_interpretation: Mapped[str] = mapped_column(Text, default="", nullable=False)

    implementation_references: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    concept_to_code_chain: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    ambiguity_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    assumptions_to_confirm: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    evidence_classification: Mapped[str] = mapped_column(String(48), default="researched_and_mapped", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)
