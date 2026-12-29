"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), ".env"],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CodeSage"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_PORT: int = 8400
    FRONTEND_URL: str = "http://localhost:3400"
    BACKEND_URL: str = "http://localhost:8400"
    LOCAL_AGENT_URL: str = "http://127.0.0.1:8401"

    # Security
    SECRET_KEY: str = "dev-secret-key-change-in-production-min-32-chars"
    ENCRYPTION_KEY: str = ""
    LOCAL_AGENT_TOKEN: str = "codesage-local-agent-dev-token"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    JWT_ALGORITHM: str = "HS256"

    # Database
    DATABASE_URL: str = "postgresql+psycopg://codesage:codesage_dev_password@localhost:5440/codesage"

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6385/0"
    CELERY_BROKER_URL: str = "redis://localhost:6385/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6385/2"
    USE_CELERY: bool = False

    # Repo storage
    REPO_STORAGE_DIR: str = str(ROOT_DIR / "data" / "repos")

    # GitHub OAuth & Webhooks
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_OAUTH_REDIRECT_URI: str = "http://localhost:8400/api/auth/github/callback"
    GITHUB_WEBHOOK_SECRET: str = ""
    GITHUB_TOKEN: str = ""

    # LLM Gateway (LiteLLM)
    LLM_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    GROQ_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    OLLAMA_API_BASE: str = ""

    # Autonomous Domain Web Research
    ENABLE_DOMAIN_WEB_RESEARCH: bool = True
    TAVILY_API_KEY: str = ""
    BRAVE_SEARCH_API_KEY: str = ""
    SERPER_API_KEY: str = ""
    DOMAIN_RESEARCH_TIMEOUT_SECONDS: float = 8.0
    DOMAIN_RESEARCH_MAX_CONCEPTS: int = 10
    DOMAIN_RESEARCH_CACHE_TTL_DAYS: int = 30

    # Observability
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "http://localhost:3300"

    # Limits
    MAX_FILE_SIZE_BYTES: int = 512 * 1024  # 512 KB per source file
    MAX_FILES_PER_REPO: int = 2500
    EMBEDDING_DIM: int = 384

    @property
    def repo_storage_path(self) -> Path:
        p = Path(self.REPO_STORAGE_DIR)
        if not p.is_absolute():
            p = (ROOT_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def has_external_llm_key(self) -> bool:
        return bool(
            self.GROQ_API_KEY
            or self.OPENAI_API_KEY
            or self.ANTHROPIC_API_KEY
            or self.GEMINI_API_KEY
            or self.OPENROUTER_API_KEY
            or self.OLLAMA_API_BASE
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
