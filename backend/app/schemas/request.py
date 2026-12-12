"""Request DTOs (with validation)."""
from __future__ import annotations

from datetime import date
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
    indicators: Optional[list[str]] = Field(
        None,
        max_length=20,
        description="indicator names from services.indicators registry; "
        "omitted = registry defaults, [] = price context only",
    )


class PositionIn(BaseModel):
    """One paper-portfolio position to import.

    Domain validation (non-empty source/symbol, market whitelist, strict
    YYYY-MM-DD entry_date) lives in portfolio_service so failures come back
    as 400 BAD_REQUEST with a readable message.
    """

    source: str = Field(..., description="signal source, e.g. a channel/analyst name")
    symbol: str = Field(..., description="ticker, e.g. AAPL / BTC-USD / 2330.TW")
    market: str = Field("us", description="us | crypto | tw")
    entry_date: str = Field(..., description="YYYY-MM-DD")
    entry_price: Optional[float] = Field(None, description="filled from daily close on refresh if omitted")
    confirm: Optional[float] = Field(None, description="confirm level (mark-only)")
    invalid: Optional[float] = Field(None, description="stop-loss level; never stops if omitted")
    note: Optional[str] = None


class ImportPositionsRequest(BaseModel):
    positions: list[PositionIn]


class BacktestRequest(BaseModel):
    """One symbol, one or more rule-based strategies over the same window."""

    symbol: str = Field(..., min_length=1, max_length=20, description="e.g. SPY / 2330.TW / BTC-USD")
    strategies: list[str] = Field(..., min_length=1, max_length=10, description="names from GET /api/backtest/strategies")
    start: Optional[date] = Field(None, description="defaults to the earliest usable bar")
    end: Optional[date] = Field(None, description="defaults to the latest bar")
    cost: float = Field(0.001, ge=0, le=0.05, description="cost per side as a fraction (0.001 = 0.1%)")
    data_source: Optional[str] = Field(
        None, description="yfinance | alpaca | fmp | finmind; defaults to settings.DATA_PROVIDER"
    )


# Chart / trade-plan timeframes. Kept short on purpose: every entry needs a
# lookback window in chart_service.LOOKBACK_DAYS (a test keeps them in sync).
Timeframe = Literal["15m", "1h", "1d", "1wk", "1mo"]


class TradePlanRequest(BaseModel):
    """One symbol, one timeframe, one strategy -> one AI trade plan."""

    symbol: str = Field(..., min_length=1, max_length=20, description="e.g. AAPL / BTC-USD / 2330.TW")
    market: Optional[str] = Field(None, description="us | crypto | tw; guessed from the symbol when omitted")
    interval: Timeframe = Field("1d", description="bar size the plan is built on")
    strategy: str = Field("trend_following", description="strategy file name under prompts/")
    model: Optional[str] = Field(None, description="opus | sonnet | haiku; defaults to settings")
    data_source: Optional[str] = Field(None, description="defaults to settings.DATA_PROVIDER")
