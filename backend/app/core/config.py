"""Application settings loaded from environment variables using Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed, validated configuration for the DataVault backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "DataVault"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: str = Field(
        default="dev-only-insecure-secret-key-change-in-production-32bytes",
        min_length=32,
    )
    encryption_key: str | None = None

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Database
    database_url: str = "postgresql+psycopg://datavault:datavault_dev@localhost:5432/datavault"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_statement_timeout_ms: int = 30000

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_task_always_eager: bool = False

    # Object Storage
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = ".datavault_storage"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket_name: str = "datavault-datasets"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False
    signed_url_expire_seconds: int = 300

    # Authentication & Rate Limiting
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    mfa_issuer_name: str = "DataVault"
    max_failed_login_attempts: int = 5
    account_lockout_minutes: int = 15
    rate_limit_requests_per_minute: int = 120
    auth_rate_limit_per_minute: int = 20

    # Upload & Quota Limits
    max_upload_size_bytes: int = 104_857_600  # 100 MiB
    max_zip_uncompressed_bytes: int = 524_288_000  # 500 MiB
    max_zip_files: int = 100
    default_org_quota_bytes: int = 10_737_418_240  # 10 GiB
    upload_chunk_size_bytes: int = 1_048_576  # 1 MiB

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    @field_validator("cors_origins")
    @classmethod
    def _strip_cors(cls, value: str) -> str:
        return ",".join(origin.strip() for origin in value.split(",") if origin.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        if not self.cors_origins:
            return []
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()


def validate_production_settings(settings: Settings) -> None:
    """Raise ValueError if insecure defaults are used in production."""
    if not settings.is_production:
        return
    if "dev-only-insecure" in settings.secret_key or "replace-with" in settings.secret_key:
        raise ValueError("SECRET_KEY must be set to a strong random value in production.")
    if not settings.encryption_key:
        raise ValueError("ENCRYPTION_KEY must be configured in production.")
    if settings.debug:
        raise ValueError("DEBUG must be disabled in production.")
