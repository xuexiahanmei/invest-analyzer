"""Application settings (env-backed) and config/path helpers.

Env values come from the repo-root `.env` (shared with the frontend). Domain
config (watchlist, default schedule) stays in YAML files under `backend/config/`.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# app/core/config.py -> core -> app -> backend
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
CONFIG_DIR = BACKEND_DIR / "config"
# Strategy prompts live at the repo root so they're easy to find and edit.
PROMPTS_DIR = PROJECT_ROOT / "prompts"


class Settings(BaseSettings):
    # AI (claude -p)
    claude_command: str = "claude"
    default_model: str = "sonnet"
    allowed_models: list[str] = Field(default_factory=lambda: ["opus", "sonnet", "haiku"])
    analysis_timeout: int = 180

    # API server
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Database (relative paths resolve under backend/)
    db_path: str = "data/analyses.db"

    # Market data provider: yfinance | alpaca | fmp | finmind
    data_provider: str = "yfinance"
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_feed: str = "iex"  # free accounts only get the "iex" feed
    fmp_api_key: str = ""
    finmind_token: str = ""  # optional: raises FinMind's quota from 300 to 600 requests/hour

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def db_file(self) -> Path:
        p = Path(self.db_path)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_yaml(path: Path) -> dict:
    """Read a YAML file; return an empty dict if it does not exist."""
    if not Path(path).exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_watchlist() -> dict[str, list[str]]:
    return load_yaml(CONFIG_DIR / "watchlist.yaml")
