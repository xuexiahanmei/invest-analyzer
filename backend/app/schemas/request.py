"""Request DTOs (with validation)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    market: str = Field(..., description="us | crypto | tw")
    strategy: str = Field("trend_following", description="strategy file name under prompts/")
    model: Optional[str] = Field(None, description="opus | sonnet | haiku; defaults to settings")
    symbols: Optional[list[str]] = Field(None, max_length=20, description="defaults to watchlist.yaml")
    lookback_days: int = Field(120, ge=10, le=730)
    interval: Literal["1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo"] = Field(
        "1d", description="yfinance interval: 1d / 1h / 15m ..."
    )
    data_source: Optional[str] = Field(
        None, description="yfinance | alpaca | fmp; defaults to settings.DATA_PROVIDER"
    )
