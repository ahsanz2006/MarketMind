from functools import lru_cache
from pathlib import Path

from pydantic import AwareDatetime, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="EQUITY_", env_ignore_empty=True
    )
    database_url: SecretStr = SecretStr("postgresql+psycopg://equity@127.0.0.1:5432/equity")
    api_token: SecretStr = SecretStr("")
    owner_id: str = "local"
    data_dir: Path = Path("Data")
    state_dir: Path = Path("var")
    duckdb_memory: str = "2GB"
    threads: int = Field(default=2, ge=1, le=2)
    max_train_rows: int = Field(default=500_000, ge=100, le=2_000_000)
    sec_user_agent: str = ""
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
