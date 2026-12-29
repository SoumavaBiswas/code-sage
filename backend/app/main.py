"""CodeSage FastAPI Application Entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, learning, projects, webhooks
from app.core.config import settings
from app.core.database import init_db_extensions
from app.core.logging import RequestTracingMiddleware, configure_logging, logger


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    init_db_extensions()
    logger.info("codesage_backend_started", port=settings.API_PORT, environment=settings.ENVIRONMENT)
    yield
    logger.info("codesage_backend_stopped")


app = FastAPI(
    title="CodeSage API",
    description="AI-powered, interactive codebase learning platform.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(RequestTracingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "http://localhost:3400",
        "http://127.0.0.1:3400",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(learning.router)
app.include_router(webhooks.router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "healthy", "service": "codesage-backend"}
