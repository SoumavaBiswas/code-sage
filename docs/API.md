# CodeSage API Reference

Interactive OpenAPI docs are available automatically at `http://localhost:8400/docs` when the backend is running.

## Authentication & Settings
- `POST /api/auth/register` — Create a new user account and receive a JWT session token.
- `POST /api/auth/login` — Authenticate with email and password.
- `GET /api/auth/me` — Return current authenticated user profile.
- `PUT /api/auth/onboarding` — Save onboarding experience assessment.
- `PUT /api/auth/settings` — Update difficulty mode, LiteLLM model/API key (encrypted), and GitHub token (encrypted).
- `GET /api/auth/github/login` — Generate GitHub OAuth authorization URL.
- `GET /api/auth/github/callback` — Complete GitHub OAuth exchange (tokens never exposed to frontend).
- `GET /api/auth/privacy-status` — Return source-code handling & active model provider disclosure.

## Discovery (GitHub & Local Workspaces)
- `POST /api/discovery/github/repo` — Validate & inspect GitHub repository metadata and branches.
- `POST /api/discovery/github/org` — Discover accessible repositories in a GitHub organization.
- `POST /api/discovery/local/browse` — Browse local directories safely.
- `POST /api/discovery/local/scan` — Recursively discover Git repos, submodules, branches, SHAs, languages, and frameworks.

## Projects, Repositories & Indexing
- `POST /api/projects` — Create a project (`github_repo`, `github_org`, or `local_workspace`).
- `GET /api/projects` — List all projects for the current user.
- `GET /api/projects/{project_id}` — Get project details, architecture summary, and repositories.
- `DELETE /api/projects/{project_id}` — Delete a project and cascade-clean its data.
- `POST /api/projects/{project_id}/repositories` — Add an additional repository to a project.
- `PATCH /api/projects/{project_id}/repositories/{repo_id}` — Toggle repository exclusion or branch.
- `POST /api/projects/{project_id}/index?incremental=false&sync=false` — Trigger full or incremental indexing.
- `GET /api/projects/{project_id}/index-status` — Poll live indexing stage, progress %, and stats.

## Course, Lessons, Tutor, Quizzes & Glossary
- `GET /api/projects/{project_id}/course` — Fetch generated course, 4-level lessons, Mermaid diagram, and concept prerequisite graph.
- `GET /api/projects/{project_id}/lessons` — List lessons with learner completion status.
- `GET /api/lessons/{lesson_id}` — Fetch full beginner-friendly lesson sections and live code snippets.
- `POST /api/lessons/{lesson_id}/complete` — Mark lesson completed and update concept mastery.
- `POST /api/tutor/chat` — Contextual AI tutor (supports `stream: true` for SSE token streaming and all 10 interactive action types).
- `GET /api/projects/{project_id}/conversations` — Retrieve persistent tutor chat history.
- `POST /api/lessons/{lesson_id}/quiz` — Generate multi-type grounded quiz questions.
- `GET /api/lessons/{lesson_id}/quiz` — List existing quiz questions for a lesson.
- `POST /api/quizzes/{quiz_id}/submit` — Submit answer, diagnose misunderstandings, and update SM-2 mastery.
- `GET /api/projects/{project_id}/glossary` — Search and browse project glossary terms.
- `GET /api/projects/{project_id}/progress` — Detailed completion progress, mastery breakdown, and due revisions.

## Code Explorer, Learn My Changes, Bookmarks & Webhooks
- `GET /api/projects/{project_id}/explorer/entities` — Query AST entities and observed/inferred relationships.
- `GET /api/projects/{project_id}/explorer/file?file_path=...` — Read redacted source file safely.
- `GET /api/projects/{project_id}/branches/refs` — List available branches and recent commits per repo.
- `POST /api/projects/{project_id}/branches/compare` — Compare branches/commits and generate 8-part change mini-course.
- `GET /api/projects/{project_id}/branches/comparisons` — List past branch comparisons.
- `GET /api/dashboard`, `GET /api/glossary`, `GET /api/bookmarks`, `POST /api/bookmarks`, `DELETE /api/bookmarks/{id}`, `GET /api/history`, `GET /api/observability/metrics`.
- `POST /api/webhooks/github` — HMAC-SHA256 verified GitHub push webhook triggering incremental re-indexing.

## Local Workspace Agent (`http://127.0.0.1:8401`)
- `GET /health` — Check agent availability and OS native folder picker support.
- `POST /pick-folder` — Open native OS folder dialog (`X-CodeSage-Agent-Token` required).
- `POST /browse` — List local subdirectories and Git repo indicators.
- `POST /scan` — Recursively discover local Git repositories and submodules.
