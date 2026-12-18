from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _is_real_secret(value: str | None) -> bool:
    """Return True only when a credential is non-empty and not an obvious placeholder."""
    if not value:
        return False
    cleaned = value.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    placeholder_markers = ("your_", "your-", "changeme", "replace_me", "placeholder", "<api_key>")
    return not any(marker in lowered for marker in placeholder_markers)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or root .env."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "GrowthDesk AI"
    APP_ENV: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    DEMO_MODE: bool = True

    # Security & JWT Auth
    JWT_SECRET_KEY: str = Field(
        default="change-this-dev-secret-before-production-use-at-least-32-chars",
        min_length=32,
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    AUTH_REGISTER_RATE_LIMIT_MAX: int = 10
    AUTH_REGISTER_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # PostgreSQL
    POSTGRES_USER: str = "growthdesk"
    POSTGRES_PASSWORD: str = "growthdesk_dev_password"
    POSTGRES_DB: str = "growthdesk_ai"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str | None = None

    # Groq LLM
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_TEMPERATURE: float = 0.1
    GROQ_MAX_TOKENS: int = 1024
    GROQ_TIMEOUT_SECONDS: float = 30.0

    # Assistant RAG & Tool-Calling / HITL bounds
    ASSISTANT_HISTORY_LIMIT: int = 8
    ASSISTANT_CONTEXT_TOP_K: int = 5
    ASSISTANT_MAX_CONTEXT_CHARS: int = 12_000
    ASSISTANT_MIN_RELEVANCE_SCORE: float = 0.20
    ASSISTANT_MAX_TOOL_ITERATIONS: int = 4
    ASSISTANT_PENDING_ACTION_TTL_MINUTES: int = 15
    ASSISTANT_MAX_PENDING_ACTIONS_PER_TURN: int = 3

    # Pinecone Vector DB
    PINECONE_API_KEY: str = ""
    PINECONE_INDEX_NAME: str = "growthdesk-knowledge"
    PINECONE_CLOUD: str = "aws"
    PINECONE_REGION: str = "us-east-1"

    # Embeddings & RAG Chunking / Search
    HF_TOKEN: str = ""
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384
    CHUNK_SIZE_CHARS: int = 800
    CHUNK_OVERLAP_CHARS: int = 120
    PINECONE_UPSERT_BATCH_SIZE: int = 50
    PINECONE_TIMEOUT_SECONDS: float = 15.0
    MAX_SEARCH_TOP_K: int = 20

    # AWS S3
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    AWS_S3_BUCKET: str = ""
    AWS_S3_PRESIGNED_UPLOAD_EXPIRES_SECONDS: int = 300
    AWS_S3_PRESIGNED_DOWNLOAD_EXPIRES_SECONDS: int = 300

    # Upload & extraction limits
    MAX_DOCUMENT_SIZE_MB: int = 20
    MAX_IMAGE_SIZE_MB: int = 15
    MAX_VIDEO_SIZE_MB: int = 200
    MIN_EXTRACTED_TEXT_CHARS: int = 20
    MAX_EXTRACTED_TEXT_CHARS: int = 500_000
    MAX_PDF_PAGES: int = 250

    # Demo accounts (used by bootstrap/seeding)
    DEMO_ADMIN_EMAIL: str = "admin@growthdesk.ai"
    DEMO_ADMIN_PASSWORD: str = "AdminDemo!2026"
    DEMO_MARKETER_EMAIL: str = "marketer@growthdesk.ai"
    DEMO_MARKETER_PASSWORD: str = "MarketerDemo!2026"

    @computed_field
    @property
    def resolved_database_url(self) -> str:
        """Return explicit DATABASE_URL or build an asyncpg URL from POSTGRES_* fields."""
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @computed_field
    @property
    def is_groq_configured(self) -> bool:
        return _is_real_secret(self.GROQ_API_KEY)

    @computed_field
    @property
    def is_pinecone_configured(self) -> bool:
        return _is_real_secret(self.PINECONE_API_KEY) and bool(self.PINECONE_INDEX_NAME.strip())

    @computed_field
    @property
    def is_s3_configured(self) -> bool:
        return (
            _is_real_secret(self.AWS_ACCESS_KEY_ID)
            and _is_real_secret(self.AWS_SECRET_ACCESS_KEY)
            and bool(self.AWS_S3_BUCKET.strip())
            and bool(self.AWS_REGION.strip())
        )

    def secret_values_for_redaction(self) -> list[str]:
        """Return sensitive strings that must never appear in logs or HTTP errors."""
        candidates = [
            self.JWT_SECRET_KEY,
            self.POSTGRES_PASSWORD,
            self.GROQ_API_KEY,
            self.PINECONE_API_KEY,
            self.HF_TOKEN,
            self.AWS_ACCESS_KEY_ID,
            self.AWS_SECRET_ACCESS_KEY,
        ]
        return [val for val in candidates if val and len(val) >= 6]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
