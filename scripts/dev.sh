#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "Starting PostgreSQL (pgvector) and Redis..."
docker compose up -d

echo "Running Alembic database migrations..."
(cd backend && .venv/bin/alembic upgrade head)

echo "Starting CodeSage Backend on http://localhost:8400 ..."
(cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8400 --reload) &
BACKEND_PID=$!

echo "Starting CodeSage Local Workspace Agent on http://127.0.0.1:8401 ..."
(backend/.venv/bin/python local-agent/agent.py) &
AGENT_PID=$!

echo "Starting CodeSage Frontend on http://localhost:3400 ..."
(cd frontend && npm run dev) &
FRONTEND_PID=$!

trap 'echo "Stopping CodeSage services..."; kill $BACKEND_PID $AGENT_PID $FRONTEND_PID 2>/dev/null || true' EXIT INT TERM
wait
