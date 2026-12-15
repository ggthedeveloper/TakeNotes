"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_PLACEHOLDERS = {
    "",
    "secret",
    "changeme",
    "replace-with-a-secure-random-secret-key-at-least-32-chars",
    "your-secret-key",
}


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "TakeNotes"
    APP_VERSION: str = "0.1.0"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    # URLs & CORS
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str = "sqlite:///./lecturenote_dev.db"

    # Redis
    REDIS_ENABLED: bool = False
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security / JWT
    JWT_SECRET_KEY: SecretStr = Field(
        default=SecretStr("dev-only-insecure-key-change-before-production-32chars"),
    )
    JWT_ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1, le=43200)

    # Rate Limiting
    AUTH_RATE_LIMIT_REQUESTS: int = 20
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    INGESTION_RATE_LIMIT_REQUESTS: int = 30
    INGESTION_RATE_LIMIT_WINDOW_SECONDS: int = 60
    EXPORT_RATE_LIMIT_REQUESTS: int = 30
    EXPORT_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # YouTube Data API v3 (server-side only)
    YOUTUBE_API_KEY: SecretStr | None = None
    YOUTUBE_API_BASE_URL: str = "https://www.googleapis.com/youtube/v3"
    YOUTUBE_CACHE_TTL_SECONDS: int = Field(default=300, ge=0, le=86400)

    # Secure Upload Storage & Limits
    UPLOAD_STORAGE_DIR: str = "./storage/uploads"
    HANDWRITING_STORAGE_DIR: str = "./storage/handwriting"
    EXPORTS_STORAGE_DIR: str = "./storage/exports"
    BACKUP_STORAGE_DIR: str = "./storage/backups"
    EXPORT_EXPIRATION_HOURS: int = Field(default=72, ge=1, le=720)
    MAX_SUBTITLE_UPLOAD_BYTES: int = Field(default=2 * 1024 * 1024, ge=1024)
    MAX_PDF_UPLOAD_BYTES: int = Field(default=25 * 1024 * 1024, ge=1024)
    MAX_AUDIO_UPLOAD_BYTES: int = Field(default=50 * 1024 * 1024, ge=1024)
    MAX_HANDWRITING_SAMPLE_BYTES: int = Field(default=20 * 1024 * 1024, ge=1024)
    MAX_REQUEST_BODY_BYTES: int = Field(default=60 * 1024 * 1024, ge=1024 * 1024)
    MAX_AUDIO_DURATION_SECONDS: int = Field(default=7200, ge=60)
    REQUIRE_HTTPS_IN_PRODUCTION: bool = True

    # Transcription Configuration
    TRANSCRIPTION_PROVIDER: Literal["mock", "openai_whisper", "local_whisper"] = "mock"
    WHISPER_MODEL: str = "whisper-1"
    LOCAL_WHISPER_MODEL: str = "base"

    # Phase 3 Lecture Understanding Defaults
    ANALYSIS_DEFAULT_LANGUAGE: str = "en"
    ANALYSIS_DEFAULT_DEPTH: Literal["concise", "standard", "deep"] = "standard"
    ANALYSIS_MAX_CHUNK_TOKENS: int = Field(default=1800, ge=200, le=16000)
    ANALYSIS_CHUNK_OVERLAP_TOKENS: int = Field(default=200, ge=0, le=2000)
    ANALYSIS_MAX_CONCURRENCY: int = Field(default=3, ge=1, le=10)
    ANALYSIS_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    ANALYSIS_CACHE_TTL_SECONDS: int = Field(default=1800, ge=0, le=86400)

    # AI Provider Configuration (server-side only)
    AI_DEFAULT_PROVIDER: str = "mock"
    AI_DEFAULT_MODEL: str = "mock-lecture-v1"
    AI_REQUEST_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_RETRIES: int = 2

    # Phase RAG-2 Retrieval Defaults
    RAG_EMBEDDING_PROVIDER: Literal["mock", "local_onnx"] = "mock"
    RAG_SEMANTIC_CANDIDATES: int = Field(default=25, ge=1, le=200)
    RAG_LEXICAL_CANDIDATES: int = Field(default=25, ge=1, le=200)
    RAG_DEFAULT_TOP_K: int = Field(default=10, ge=1, le=50)
    RAG_MAX_TOP_K: int = Field(default=50, ge=1, le=100)
    RAG_RRF_K: int = Field(default=60, ge=1, le=200)
    RAG_MAX_QUERY_LENGTH: int = Field(default=1000, ge=16, le=4000)

    # Phase RAG-3 Context Assembly & Generation Defaults
    RAG_MAX_CONTEXT_TOKENS: int = Field(default=1800, ge=256, le=16000)
    RAG_RESERVED_OUTPUT_TOKENS: int = Field(default=512, ge=128, le=4096)
    RAG_MAX_EVIDENCE_CHUNKS: int = Field(default=8, ge=1, le=20)
    RAG_MAX_CHUNKS_PER_LECTURE: int = Field(default=3, ge=1, le=10)
    RAG_MAX_CHUNKS_PER_SOURCE: int = Field(default=4, ge=1, le=15)
    RAG_MIN_RETRIEVAL_SCORE: float = Field(default=0.0, ge=0.0, le=1.0)

    # Phase RAG-4 Query Intelligence, Diversity & Optional Reranking
    RAG_ENABLE_QUERY_INTELLIGENCE: bool = True
    RAG_ENABLE_QUERY_EXPANSION: bool = True
    RAG_ENABLE_DECOMPOSITION: bool = True
    RAG_MAX_QUERY_VARIANTS: int = Field(default=4, ge=1, le=8)
    RAG_RERANKER_ENABLED: bool = False
    RAG_RERANKER_PROVIDER: Literal["none", "mock", "local_onnx"] = "none"
    RAG_RERANKER_TOP_N: int = Field(default=12, ge=1, le=50)
    RAG_DIVERSITY_MAX_PER_LECTURE: int = Field(default=3, ge=1, le=10)

    GEMINI_API_KEY: SecretStr | None = None
    OPENAI_API_KEY: SecretStr | None = None
    ANTHROPIC_API_KEY: SecretStr | None = None
    OPENROUTER_API_KEY: SecretStr | None = None
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    @field_validator(
        "YOUTUBE_API_KEY",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENROUTER_API_KEY",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, value: str | SecretStr | None) -> str | SecretStr | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_production_security(self) -> "Settings":
        if self.APP_ENV in {"staging", "production"}:
            secret = self.JWT_SECRET_KEY.get_secret_value().strip()
            if (
                secret in _INSECURE_JWT_PLACEHOLDERS
                or secret.startswith("dev-only-")
                or len(secret) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong random value (>= 32 chars) "
                    "in staging/production environments."
                )
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard '*' CORS origin is not allowed in staging/production.")
        if self.APP_ENV == "production":
            if self.DATABASE_URL.strip().lower().startswith("sqlite"):
                raise ValueError(
                    "SQLite is not permitted in production; configure PostgreSQL DATABASE_URL."
                )
            if self.REQUIRE_HTTPS_IN_PRODUCTION and (
                not self.FRONTEND_URL.startswith("https://")
                or not self.BACKEND_URL.startswith("https://")
            ):
                raise ValueError(
                    "FRONTEND_URL and BACKEND_URL must use HTTPS in production."
                )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins

    def configured_secret_values(self) -> list[str]:
        """Return non-empty secret values for log redaction."""
        candidates = [
            self.JWT_SECRET_KEY,
            self.YOUTUBE_API_KEY,
            self.GEMINI_API_KEY,
            self.OPENAI_API_KEY,
            self.ANTHROPIC_API_KEY,
            self.OPENROUTER_API_KEY,
        ]
        secrets: list[str] = []
        for item in candidates:
            if item is not None:
                val = item.get_secret_value().strip()
                if val:
                    secrets.append(val)
        return secrets


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
