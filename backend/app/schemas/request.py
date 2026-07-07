"""Request DTOs (with validation)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    market: str = Field(..., description="us | crypto | tw")
    strategy: str = Field("trend_following", description="strategy file name under prompts/")
    model: Optional[str] = Field(None, description="opus | sonnet | haiku; defaults to settings")
    symbols: Optional[list[str]] = Field(None, description="defaults to watchlist.yaml")
    lookback_days: int = Field(120, ge=10, le=730)
    interval: str = Field("1d", description="yfinance interval: 1d / 1h / 15m ...")
