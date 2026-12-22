import os
import secrets
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, AliasChoices, model_validator

_KNOWN_INSECURE_DEFAULTS = {
    "documind_ai_super_secret_jwt_key_enterprise_2026_change_in_production",
    "documind_ai_super_secret_jwt_key_enterprise_2026_production_grade_hardened_security_token_secret_min64chars",
    "documind_test_webhook_secret_hmac_2026",
    "changeme",
    "secret",
}


def is_render_runtime() -> bool:
    """Detect whether the process is running inside Render infrastructure."""
    return any(
        os.getenv(var)
        for var in ("RENDER", "RENDER_SERVICE_ID", "RENDER_EXTERNAL_URL", "RENDER_INSTANCE_ID")
    )


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to explicitly use the psycopg2 driver."""
    cleaned = (url or "").strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg2://" + cleaned[len("postgres://"):]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg2://" + cleaned[len("postgresql://"):]
    return cleaned


class Settings(BaseSettings):
    PROJECT_NAME: str = "DocuMind AI"
    VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"
    PUBLIC_API_BASE_URL: Optional[str] = Field(default=None, validation_alias="PUBLIC_API_BASE_URL")
    ENVIRONMENT: str = Field(default="development", validation_alias="ENVIRONMENT")
    DEBUG: bool = True

    # Security & Auth (loaded from env; never ship static production secrets)
    SECRET_KEY: str = Field(
        default="",
        validation_alias=AliasChoices("JWT_SECRET_KEY", "SECRET_KEY")
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30  # 30 minutes access token
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Database (PostgreSQL required on Render/production; SQLite allowed only in local dev/test)
    DATABASE_URL: str = Field(
        default="sqlite:///./documind.db",
        validation_alias="DATABASE_URL"
    )

    @model_validator(mode="after")
    def validate_production_configuration(self):
        on_render = is_render_runtime()
        is_prod = self.ENVIRONMENT.lower() == "production" or on_render

        # Normalize PostgreSQL driver prefix
        self.DATABASE_URL = normalize_database_url(self.DATABASE_URL)

        # Prevent silent fallback to ephemeral SQLite on Render or in production
        if is_prod and (not self.DATABASE_URL or self.DATABASE_URL.startswith("sqlite")):
            raise ValueError(
                "CRITICAL DATABASE ERROR: Ephemeral SQLite is forbidden on Render or in production. "
                "Configure a persistent PostgreSQL DATABASE_URL environment variable."
            )

        # Validate or provision JWT_SECRET_KEY
        if not self.SECRET_KEY:
            if is_prod:
                raise ValueError(
                    "CRITICAL SECURITY ERROR: JWT_SECRET_KEY must be explicitly set in production/Render "
                    "(at least 64 cryptographically random characters)."
                )
            # Local development / automated test fallback: process-scoped random key (no static hardcoded secret)
            self.SECRET_KEY = secrets.token_hex(48)

        if len(self.SECRET_KEY) < 64:
            raise ValueError(
                "CRITICAL SECURITY ERROR: JWT_SECRET_KEY must be at least 64 characters long."
            )

        if self.SECRET_KEY.lower() in _KNOWN_INSECURE_DEFAULTS or "change_in_production" in self.SECRET_KEY.lower():
            if is_prod:
                raise ValueError(
                    "CRITICAL SECURITY ERROR: Insecure placeholder JWT_SECRET_KEY rejected in production/Render. "
                    "Generate a fresh 64+ character random secret (e.g. openssl rand -hex 32)."
                )

        if self.ENABLE_LIVE_PAYMENTS and (
            not self.RAZORPAY_WEBHOOK_SECRET or self.RAZORPAY_WEBHOOK_SECRET in _KNOWN_INSECURE_DEFAULTS
        ):
            raise ValueError(
                "CRITICAL SECURITY ERROR: RAZORPAY_WEBHOOK_SECRET must be set to a live secret when ENABLE_LIVE_PAYMENTS=true."
            )

        return self

    # Redis / Celery
    REDIS_URL: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    CELERY_BROKER_URL: Optional[str] = Field(default=None, validation_alias="CELERY_BROKER_URL")

    # Qdrant Vector DB (Open Source Free Tier)
    QDRANT_URL: str = Field(default="http://localhost:6333", validation_alias="QDRANT_URL")

    # Storage: MinIO (Local S3-compatible) & Local Storage
    STORAGE_TYPE: str = Field(default="local", validation_alias="STORAGE_TYPE")  # local or minio
    UPLOAD_DIR: str = Field(default="storage/uploads", validation_alias="UPLOAD_DIR")
    DELETE_RAW_UPLOAD_AFTER_EXTRACTION: bool = Field(
        default=True,
        validation_alias="DELETE_RAW_UPLOAD_AFTER_EXTRACTION",
    )
    MINIO_ENDPOINT: str = Field(default="localhost:9000", validation_alias="MINIO_ENDPOINT")
    MINIO_ACCESS_KEY: str = Field(default="minioadmin", validation_alias="MINIO_ACCESS_KEY")
    MINIO_SECRET_KEY: str = Field(default="minioadmin", validation_alias="MINIO_SECRET_KEY")
    MINIO_BUCKET: str = Field(default="documind-documents", validation_alias="MINIO_BUCKET")
    MINIO_SECURE: bool = Field(default=False, validation_alias="MINIO_SECURE")

    MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024  # Strict 10 MB limit
    ALLOWED_EXTENSIONS: List[str] = [
        "pdf", "png", "jpg", "jpeg"
    ]
    ALLOWED_MIME_TYPES: List[str] = [
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg"
    ]

    # AI Free-First Architecture: Gemini (Primary) + Groq (Fallback)
    AI_PRIMARY_PROVIDER: str = Field(default="gemini", validation_alias="AI_PRIMARY_PROVIDER")
    AI_FALLBACK_PROVIDER: str = Field(default="groq", validation_alias="AI_FALLBACK_PROVIDER")
    GEMINI_API_KEY: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    GROQ_API_KEY: Optional[str] = Field(default=None, validation_alias="GROQ_API_KEY")
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash", validation_alias="GEMINI_MODEL")
    GROQ_MODEL: str = Field(default="openai/gpt-oss-120b", validation_alias="GROQ_MODEL")

    # Document Privacy & Cost Protection
    DISABLE_EXTERNAL_AI: bool = Field(default=False, validation_alias="DISABLE_EXTERNAL_AI")
    DAILY_REQUEST_LIMIT: int = Field(default=1500, validation_alias="DAILY_REQUEST_LIMIT")
    MONTHLY_TOKEN_BUDGET: int = Field(default=1000000, validation_alias="MONTHLY_TOKEN_BUDGET")
    SAFE_QUOTA_MODE: bool = Field(default=True, validation_alias="SAFE_QUOTA_MODE")

    # Business Logic Defaults
    CONFIDENCE_THRESHOLD: float = 0.85
    AUTO_APPROVE_THRESHOLD: float = 0.98
    TAX_TOLERANCE_AMOUNT: float = 2.0  # ₹2.00 tolerance
    DEFAULT_CURRENCY: str = "INR"

    # Commercial Billing & Webhooks (Sandbox/Disabled by default)
    RAZORPAY_WEBHOOK_SECRET: str = Field(default="documind_test_webhook_secret_hmac_2026", validation_alias="RAZORPAY_WEBHOOK_SECRET")
    ENABLE_LIVE_PAYMENTS: bool = Field(default=False, validation_alias="ENABLE_LIVE_PAYMENTS")

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://documind.kizuna2026.workers.dev",
        "https://documind-ai.kizuna2026.workers.dev",
        "https://documind-platform.kizuna2026.workers.dev",
        "https://automation-website.kizuna2026.workers.dev",
        "https://documind-ai-40w.pages.dev",
        "https://documind-platform.pages.dev",
        "https://automation-website-pyp9.onrender.com",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()

# Ensure local upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
