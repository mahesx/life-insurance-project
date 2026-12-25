import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Payer Intelligence AI"
    app_env: str = "development"
    debug: bool = True

    # Primary production database is PostgreSQL.
    # For local workstation execution without PostgreSQL running, pass
    # DATABASE_URL=sqlite:///./data/payer_intelligence.db
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://payer_intel:payer_intel_dev@localhost:5432/payer_intelligence",
    )

    storage_backend: str = "local"
    storage_dir: str = "./data/storage"
    max_upload_mb: int = 25

    llm_provider: str = "auto"  # auto | gemini | openai | deterministic
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    ingestion_user_agent: str = "PayerIntelligenceAI/1.0 (public policy research; respects robots.txt)"
    ingestion_rate_limit_seconds: float = 2.0
    ingestion_timeout_seconds: int = 30
    ingestion_max_retries: int = 2

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        p.mkdir(parents=True, exist_ok=True)
        (p / "originals").mkdir(parents=True, exist_ok=True)
        (p / "extracted").mkdir(parents=True, exist_ok=True)
        return p

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def active_llm_provider(self) -> str:
        pref = (self.llm_provider or "auto").lower()
        if pref == "deterministic":
            return "deterministic_fallback"
        if pref == "gemini" and self.gemini_api_key:
            return "llm_gemini"
        if pref == "openai" and self.openai_api_key:
            return "llm_openai"
        if pref == "auto":
            if self.gemini_api_key:
                return "llm_gemini"
            if self.openai_api_key:
                return "llm_openai"
        return "deterministic_fallback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
