from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="EQUITY_", env_ignore_empty=True
    )
    database_url: SecretStr = SecretStr("postgresql+psycopg://equity@127.0.0.1:5432/equity")
    api_token: SecretStr = SecretStr("")
    owner_id: str = "local"
    auth_mode: Literal["local", "accounts"] = "local"
    allow_registration: bool = False
    provider_jobs_enabled: bool = True
    candidate_retraining_enabled: bool = False
    access_token_seconds: int = Field(default=900, ge=60, le=3600)
    refresh_token_seconds: int = Field(default=604800, ge=3600, le=2592000)
    auth_requests_per_minute: int = Field(default=10, ge=1, le=100)
    api_requests_per_minute: int = Field(default=120, ge=1, le=10000)
    cors_origins: list[str] = []

    @field_validator("cors_origins")
    @classmethod
    def explicit_origins(cls, value: list[str]) -> list[str]:
        from urllib.parse import urlsplit

        for origin in value:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or "*" in origin
            ):
                raise ValueError("CORS requires explicit HTTP origins without paths or credentials")
        return value

    data_dir: Path = Path("Data")
    state_dir: Path = Path("var")
    duckdb_memory: str = "2GB"
    threads: int = Field(default=2, ge=1, le=2)
    max_train_rows: int = Field(default=500_000, ge=100, le=2_000_000)
    sec_user_agent: str = Field(default="", repr=False, exclude=True)
    provider_timeout_seconds: float = Field(default=30, ge=1, le=120)
    provider_cache_seconds: int = Field(default=300, ge=0, le=86400)
    provider_circuit_seconds: int = Field(default=300, ge=1, le=3600)
    finnhub_api_key: SecretStr = SecretStr("")
    fred_api_key: SecretStr = SecretStr("")
    finbert_revision: str = ""
    finbert_available_at: AwareDatetime | None = None
    finbert_vintage_evidence: str = ""
    news_archive_lag_hours: int = Field(default=24, ge=1, le=168)

    @field_validator("duckdb_memory")
    @classmethod
    def bounded_memory(cls, value: str) -> str:
        import re

        match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(MB|GB)", value.upper())
        if match is None or not 0 < float(match[1]) * (1000 if match[2] == "GB" else 1) <= 2000:
            raise ValueError("Analytics managed-memory budget must be positive and at most 2GB")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
