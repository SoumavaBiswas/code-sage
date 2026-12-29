# CodeSage — Your Personal AI Codebase Tutor

**Teach the codebase, not just explain the code.**

CodeSage is an AI-powered, interactive codebase learning platform that analyzes real GitHub repositories, GitHub organizations, and local multi-repository workspaces, synthesizes their architecture, and automatically builds a beginner-to-advanced interactive curriculum with a patient AI tutor.

---

## Core Capabilities

- **Three Real Project Connection Methods**
  - **GitHub Repository:** Connect public or private repositories (GitHub OAuth or read-only PAT), inspect metadata, select branches, and incrementally sync commits/webhooks.
  - **GitHub Organization:** Discover accessible repositories, select individual or all repositories, detect shared libraries & cross-repo dependencies, and generate a unified org-wide curriculum.
  - **Local Workspace:** Genuine local filesystem access via the authenticated **CodeSage Local Workspace Agent** (`127.0.0.1:8401`, native OS folder dialog + interactive directory browser) with recursive `.git` repo discovery, nested repo & submodule detection, `.gitignore` compliance, and change detection. Never modifies or executes source code.
- **13-Step Codebase Intelligence Engine**
  - Multi-language Tree-sitter AST parsing (`Python`, `JavaScript`, `TypeScript/TSX`, `Java`, `Go`, `C++`, `C#`, `Rust`, `PHP`) + Python stdlib AST enrichment.
  - Extracts modules, classes, functions, methods, signatures, API endpoints, database models, workers, event producers/consumers, tests, entrypoints, integrations, and design patterns.
  - Distinguishes **Observed** vs **Inferred** code & cross-repository relationships.
  - Hybrid **pgvector + keyword + relationship-graph** retrieval.
- **Automatic 6-Level Senior-Engineer Onboarding Curriculum**
  - Teaches **software systems** (not programming language syntax): `Level 1 Product & Business Context` → `Level 2 System Architecture & Entity Lifecycles` → `Level 3 Core Business Workflows (with AST-verified Mermaid sequence diagrams)` → `Level 4 Deep Implementation & Ownership` → `Level 5 Operations, Failure Scenarios & Resilience Gaps` → `Level 6 Debugging Playbooks & Change Impact Analysis`.
  - Every lesson follows the 11-part knowledge-transfer format and is scored against a 10-criterion KT quality rubric.
- **Senior-Engineer KT AI Tutor (LangGraph + LiteLLM)**
  - Patient, conversational knowledge-transfer explanations grounded in verified file paths, line ranges, callers/callees, and entity lifecycles—explicitly distinguishing verified behavior from inferred intent and gaps.
  - Streaming SSE responses and 10 KT quick controls (`Trace execution flow`, `Where to debug?`, `Change impact`, `What if it fails?`, `Why this design?`, `Real-world analogy`, `Walk through logic`, `Explain more simply`, `Check understanding`, `I'm confused`).
  - Automatic faithfulness & beginner-clarity evaluation plus prompt-injection sandboxing & secret redaction.
- **Persistent Learning Memory & Spaced Repetition**
  - Independent progress per user-project pair, SM-2 spaced repetition for `ConceptMastery`, interactive quizzes (MCQ, True/False, Identify Function, Explain, Execution Flow, etc.) with misunderstanding diagnosis, searchable project glossary, bookmarks, and learning history.
- **Learn My Changes**
  - Compare any base branch, feature branch, or commit range to generate an 8-part mini-course explaining AI-generated or teammate code changes—grounded strictly in observed git diffs without inventing intent.
- **Incremental Indexing & Lesson Invalidation**
  - GitHub push webhooks and local workspace rescans re-parse only changed files, regenerate affected embeddings, and flag impacted lessons as `is_outdated`.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, shadcn/ui patterns, Mermaid, Lucide |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Database & Vector Search | PostgreSQL 16 + `pgvector` + `pg_trgm` |
| Cache & Background Jobs | Redis 7 + Celery (optional worker) |
| Code Intelligence | Tree-sitter (`tree-sitter-language-pack`), Python `ast`, `pathspec` |
| AI Workflows & Gateway | LangGraph (`StateGraph`), LiteLLM |
| Local Workspace Bridge | Standalone authenticated Python daemon (`local-agent/agent.py`) |

---

## Quick Start (Local Development)

### Prerequisites
- Docker & Docker Compose
- Python 3.11+ (`uv` recommended)
- Node.js 20+ & `npm`
- `git`

### 1. Environment Configuration
Copy `.env.example` to `.env` and fill in optional credentials (GitHub OAuth and/or an LLM API key such as `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`).

> **Note:** CodeSage works out of the box even without an external LLM key using its local AST-grounded pedagogical synthesizer, and seamlessly upgrades to live LiteLLM streaming as soon as you add an API key in `.env` or in **Settings**.

### 2. Start PostgreSQL (`pgvector`) & Redis
```bash
docker compose up -d
```
- PostgreSQL + `pgvector`: `localhost:5440`
- Redis: `localhost:6385`

### 3. Setup & Run Backend (`http://localhost:8400`)
```bash
cd backend
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e .
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8400 --reload
```

### 4. Run Standalone Local Workspace Agent (`http://127.0.0.1:8401`)
```bash
backend/.venv/bin/python local-agent/agent.py
```

### 5. Setup & Run Frontend (`http://localhost:3400`)
```bash
cd frontend
npm install
npm run dev
```

Or start all services together with:
```bash
./scripts/dev.sh
```

Then open **http://localhost:3400**, create an account, complete the quick onboarding assessment, and connect your first GitHub repo, GitHub organization, or local workspace!

---

## Environment Variables Reference

See [.env.example](.env.example) for the full annotated list:
- `DATABASE_URL` — PostgreSQL connection string (`postgresql+psycopg://...`)
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `USE_CELERY`
- `SECRET_KEY`, `ENCRYPTION_KEY` (Fernet key for encrypting GitHub tokens & user LLM API keys)
- `LOCAL_AGENT_TOKEN`, `LOCAL_AGENT_URL`
- `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_OAUTH_REDIRECT_URI`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_TOKEN`
- `LLM_MODEL`, `EMBEDDING_MODEL`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `OLLAMA_API_BASE`
- `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`

---

## Running Tests

### Backend End-to-End Integration Suite
```bash
cd backend
.venv/bin/pytest -v
```

### Frontend TypeScript & Production Build Verification
```bash
cd frontend
npm run build
```

---

## Additional Documentation

- [Architecture Guide](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [API Reference](docs/API.md)
