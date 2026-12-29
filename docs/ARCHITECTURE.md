# CodeSage Architecture

## System Overview

```mermaid
flowchart LR
    Web["Next.js Frontend (:3400)"] -->|REST + SSE| API["FastAPI Backend (:8400)"]
    Web -->|Token Auth + CORS| Agent["Local Workspace Agent (:8401)"]
    API --> PG["PostgreSQL 16 + pgvector (:5440)"]
    API --> Redis["Redis 7 (:6385)"]
    Redis --> Celery["Celery Worker (Optional)"]
    API --> Parser["Tree-sitter + Python AST Engine"]
    API --> LG["LangGraph Workflows"]
    LG --> LLM["LiteLLM Gateway / Local AST Synthesizer"]
    API --> GH["GitHub REST API & Safe Git Clone"]
```

## 13-Step Codebase Indexing Pipeline

Implemented in `backend/app/services/indexing_service.py`:

1. **Repository Discovery:** GitHub repo/org API discovery or recursive local `.git` / `.gitmodules` scanning.
2. **File Discovery:** Directory walk skipping excluded build/cache/dependency directories.
3. **File Filtering:** Enforces `.gitignore` (`pathspec`), binary detection, file size bounds, and secret file exclusion (`.env*`, `*.pem`, `*.key`, credentials).
4. **Language Detection:** Maps extensions & filenames across Python, JS, TS/TSX, Java, Go, C++, C#, Rust, PHP, Prisma, SQL, Docker, YAML/TOML/JSON.
5. **AST Parsing:** Tree-sitter (`tree-sitter-language-pack`) across 9 languages + Python `ast` enrichment.
6. **Symbol Extraction:** Modules, classes, functions, methods, signatures, docstrings, decorators, API endpoints, DB models, workers, events, entrypoints, tests.
7. **Dependency Analysis:** Imports, framework manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, `composer.json`), external integrations.
8. **Relationship Extraction:** Explicit (`is_inferred=False`) imports, inheritance, call edges, API-to-handler links, plus cross-repository package/HTTP/event relationships.
9. **Code Chunking:** Symbol-aligned chunks with line numbers and SHA-256 content hashes.
10. **Embedding Generation:** 384-d L2-normalized vectors via LiteLLM embeddings (or deterministic multi-gram semantic hashing fallback offline).
11. **Vector Indexing:** Stored in PostgreSQL `code_chunks.embedding` (`pgvector`) for hybrid cosine + lexical + graph retrieval.
12. **Architecture Synthesis:** LangGraph synthesizes purpose, components, execution flow, and a Mermaid diagram.
13. **Curriculum & Glossary Generation:** LangGraph extracts concepts, builds an acyclic prerequisite DAG, generates 4-level beginner-friendly lessons, and populates the project glossary.

## LangGraph Workflows (`backend/app/services/workflows/`)

1. **Curriculum Workflow (`curriculum_workflow.py`):**
   `analyze_repository` → `synthesize_architecture` → `extract_concepts` → `identify_prerequisites` → `generate_curriculum` → `validate_curriculum`
2. **Teaching Workflow (`teaching_workflow.py`):**
   `retrieve_learner_memory` → `retrieve_lesson_and_concepts` → `retrieve_source_code` → `generate_explanation` → `validate_and_evaluate`
3. **Assessment Workflow (`assessment_workflow.py`):**
   `evaluate_answer` → `update_mastery_sm2` (SM-2 spaced repetition + misunderstanding tracking)
4. **Branch Analysis Workflow (`branch_analysis_workflow.py`):**
   `fetch_changes` → `identify_changed_symbols` → `resolve_dependencies` → `generate_change_curriculum`

## Security & Trust Boundaries

- **Read-Only Source Handling:** Git operations run with `-c core.hooksPath=/dev/null` and `-c protocol.file.allow=never`. User code is never executed or modified.
- **Credential Encryption:** User GitHub OAuth/PAT tokens and LLM API keys are encrypted at rest with Fernet (`cryptography`) and never returned to the browser.
- **SSRF & URL Validation:** Only `https://github.com` URLs are accepted; resolved IPs are checked against private/loopback/reserved ranges.
- **Path Traversal Prevention:** File reader resolves paths and enforces `candidate.relative_to(repo_root)`.
- **Secret Redaction & Prompt-Injection Defense:** Regex secret redaction removes API keys, GitHub tokens, private keys, and DB credentials before indexing or LLM prompts. Code sent to LLMs is wrapped in `<untrusted_code>` delimiters with explicit system prompt instructions ignoring embedded directives.
- **Local Workspace Agent Security:** Listens exclusively on `127.0.0.1:8401`, validates `X-CodeSage-Agent-Token`, and restricts CORS to localhost origins.
