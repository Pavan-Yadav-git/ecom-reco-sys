from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "ecom-reco-sys"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "dev-only-insecure-change-me-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_per_minute: int = 120

    # Database
    database_url: str = "sqlite:///./ecom_reco_sys.db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    auto_create_tables: bool = True

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True
    cache_ttl_seconds: int = 300
    cache_bypass: bool = False

    # Pretrained embedding model (NO LLM, NO fine-tuning)
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_version: str = "1.0.0"
    embedding_dimension: int = 384
    embedding_device: str = "cpu"
    embedding_batch_size: int = 32
    embedding_cache_dir: str = "./model_cache"
    embedding_lazy_load: bool = True
    embedding_inference_enabled: bool = False
    embedding_allow_fallback: bool = True
    embedding_download_enabled: bool = False
    seed_skip_embeddings: bool = False

    # Recommendation defaults
    reco_content_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    reco_popularity_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    reco_cooccurrence_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    reco_recency_weight: float = Field(default=0.15, ge=0.0, le=1.0)
    reco_default_limit: int = Field(default=12, ge=1, le=50)
    reco_similarity_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    reco_category_diversity: float = Field(default=0.7, ge=0.0, le=1.0)

    # Search defaults
    search_keyword_weight: float = Field(default=0.45, ge=0.0, le=1.0)
    search_semantic_weight: float = Field(default=0.55, ge=0.0, le=1.0)

    # MLflow (optional)
    mlflow_enabled: bool = False
    mlflow_tracking_uri: str = "http://localhost:5000"
    mlflow_experiment_name: str = "ecom-reco-sys"

    # Monitoring & logging
    prometheus_enabled: bool = True
    log_level: str = "INFO"
    log_format: str = "json"

    @field_validator("app_env")
    @classmethod
    def normalize_env(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
