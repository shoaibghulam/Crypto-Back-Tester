"""Application settings loaded from environment / .env (pydantic-settings).

Fail-fast: fields without a default are required at startup, so a
misconfigured deployment errors immediately instead of at first use.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────────
    app_name: str = "Crypto Backtesting Platform"
    environment: Literal["development", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # ── Security (REQUIRED) ──────────────────────────────────────────────────
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./backtester.db"

    # ── CORS ─────────────────────────────────────────────────────────────────
    # NoDecode: keep pydantic-settings from JSON-parsing the env value; our
    # validator below splits the comma-separated string instead.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    # ── Backtest defaults ────────────────────────────────────────────────────
    backtest_default_initial_capital: float = 10_000.0
    backtest_default_taker_fee_rate: float = 0.0004
    backtest_default_slippage_pct: float = 0.0005

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        # Accept a comma-separated string from the environment.
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Cached singleton so settings are parsed once per process."""
    return Settings()  # type: ignore[call-arg]  # values come from env
