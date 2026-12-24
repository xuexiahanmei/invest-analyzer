"""Shared pytest fixtures.

Inserts the backend directory onto sys.path so `app` is importable when
pytest is run from backend/ (mirrors how run.py / uvicorn resolve it), and
provides a fixture that points the repository at an isolated, initialized
temp SQLite database for every test that needs one.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402 (must follow the sys.path insert above)

from app.core.config import Settings  # noqa: E402
from app.repositories import analysis_repository  # noqa: E402
from app.services import market_context  # noqa: E402


@pytest.fixture(autouse=True)
def offline_market_context(monkeypatch):
    """Cut market_context's network lookups in every test: briefs then say the
    lookup failed. test_market_context.py serves canned data instead."""

    def offline(*_args):
        raise ConnectionError("offline test")

    for lookup in ("_earnings_calendar", "_releases", "_chip_frames"):
        monkeypatch.setattr(market_context, lookup, offline)


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point analysis_repository at a fresh temp database and initialize it.

    Replaces the module-level `get_settings` reference directly, so the
    @lru_cache on the real get_settings() is never involved.
    """
    db_path = tmp_path / "t.db"
    monkeypatch.setattr(
        analysis_repository, "get_settings", lambda: Settings(db_path=str(db_path))
    )
    analysis_repository.init_db()
    return db_path
