# CodeSage Database Schema

Normalized PostgreSQL 16 schema with `pgvector` (`Vector(384)`) and `pg_trgm`, managed via Alembic (`backend/alembic/versions/`).

## Tables (22 Domain Tables)

| Table | Purpose | Key Relationships / Indexes |
|---|---|---|
| `users` | Accounts, GitHub OAuth link, encrypted tokens, adaptive `experience_profile`, default difficulty | Unique `email`, `username`, `github_id` |
| `projects` | Independent learning projects (`github_repo`, `github_org`, `local_workspace`), indexing state, architecture summary | FK `user_id` → `users.id` (tenant isolated) |
| `repositories` | Individual repositories within a project (branch, commit SHA, remote, submodule flag, excluded flag, languages, frameworks) | FK `project_id` → `projects.id`, self-FK `parent_repo_id` |
| `workspace_configurations` | Local workspace root path, excluded repos, ignore patterns, incremental `scan_manifest` | Unique FK `project_id` → `projects.id` |
| `code_entities` | AST symbols (`module`, `class`, `function`, `method`, `endpoint`, `model`, `worker`, `event_producer`, `event_consumer`, `config`, `test`, `entrypoint`) | Indexed on `(project_id, entity_type)`, `(repository_id, file_path)`, `(project_id, name)` |
| `code_relationships` | Directed edges (`calls`, `imports`, `inherits`, `api_invokes`, `produces_event`, `consumes_event`, `repo_depends_on`, `service_communicates`) with `is_inferred` & evidence | Indexed on `(project_id, relationship_type)`, `source_entity_id`, `target_entity_id` |
| `code_chunks` | Symbol-aware source chunks with `content_hash` and `embedding Vector(384)` | Indexed on `(project_id, file_path)`, `(repository_id, content_hash)` |
| `courses` | Generated curriculum metadata, Mermaid diagram, commit version | FK `project_id` → `projects.id` |
| `concepts` | Extracted project concepts with slug, difficulty, importance, related files/symbols | Unique `(project_id, slug)` |
| `concept_prerequisites` | Directed prerequisite DAG between concepts | Unique `(concept_id, prerequisite_concept_id)` |
| `lessons` | 4-level structured lessons (`content_json`, `knowledge_checks`, `is_outdated`, `outdated_reason`) | Indexed on `(course_id, level, order_index)` |
| `learner_progress` | Per-user, per-lesson completion state, difficulty mode, time spent | Unique `(user_id, lesson_id)` |
| `concept_mastery` | Per-user, per-concept mastery status, confidence, quiz score, misunderstandings, SM-2 `next_review_at` & `ease_factor` | Unique `(user_id, project_id, concept_id)` |
| `conversations` | Contextual tutor chat sessions per user/project/lesson | Indexed on `(user_id, project_id)` |
| `messages` | Tutor & learner turns with verified `code_references`, latency, token usage, cost, and `evaluation_scores` | Indexed on `(conversation_id, created_at)` |
| `glossary_entries` | Project-specific glossary with beginner + technical definitions, practical examples, code refs | Unique `(project_id, slug)` |
| `quiz_questions` | Multi-format grounded quiz questions (`mcq`, `true_false`, `identify_function`, `explain`, `predict_output`, `code_snippet`, `debug`, `execution_flow`) | Indexed on `lesson_id` |
| `quiz_attempts` | Learner answers, scores, feedback, identified misunderstandings, simpler examples | Indexed on `(user_id, project_id)` |
| `bookmarks` | User bookmarks for lessons, glossary entries, entities, or files | Unique `(user_id, project_id, item_type, item_id)` |
| `indexed_commits` | Commit-level incremental indexing log (added/modified/deleted files, changed symbols, affected lessons) | Indexed on `(repository_id, commit_sha)` |
| `branch_comparisons` | Saved Learn My Changes comparisons (`base_ref`, `head_ref`, diff summary, changed symbols, 8-part mini-course) | FK `project_id`, `repository_id`, `user_id` |
| `llm_call_logs` | Observability log of LLM workflow calls, latency, token counts, cost, and errors | Indexed on `(project_id, created_at)` |
