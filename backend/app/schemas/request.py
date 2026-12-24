"""Request DTOs (with validation)."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


# Bar sizes an analysis can use. Every entry needs a default history window in
# services.timeframes.LOOKBACK_DAYS (a test keeps them in sync).
AnalysisInterval = Literal[
    "1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "4h", "1d", "5d", "1wk", "1mo"
]
# The shorter list offered for charts and trade plans.
Timeframe = Literal["15m", "1h", "4h", "1d", "1wk", "1mo"]

MAX_LOOKBACK_DAYS = 365 * 20


class AnalyzeRequest(BaseModel):
    market: str = Field(..., description="us | crypto | tw")
    strategy: str = Field("trend_following", description="strategy file name under prompts/")
    model: Optional[str] = Field(None, description="opus | sonnet | haiku; defaults to settings")
    symbols: Optional[list[str]] = Field(None, max_length=20, description="defaults to watchlist.yaml")
    lookback_days: Optional[int] = Field(
        None, ge=1, le=MAX_LOOKBACK_DAYS,
        description="days of history to load; omitted = enough for SMA200 at this interval",
    )
    interval: AnalysisInterval = Field("1d", description="yfinance interval: 1d / 4h / 1h / 15m ...")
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
    direction: str = Field("long", description="long | short")
    entry_date: str = Field(..., description="YYYY-MM-DD")
    entry_price: Optional[float] = Field(None, description="filled from daily close on refresh if omitted")
    confirm: Optional[float] = Field(None, description="confirm level (mark-only)")
    invalid: Optional[float] = Field(None, description="stop-loss level; never stops if omitted")
    target: Optional[float] = Field(None, description="take-profit level; never takes profit if omitted")
    note: Optional[str] = None


class ImportPositionsRequest(BaseModel):
    positions: list[PositionIn]


class AddPositionRequest(BaseModel):
    """One position added by hand; stop, entry and target must be in the right order."""

    source: str = Field(..., max_length=50, description="who or what the idea came from")
    symbol: str = Field(..., min_length=1, max_length=20, description="ticker, e.g. AAPL / BTC-USD / 2330.TW")
    market: Optional[str] = Field(None, description="us | crypto | tw; guessed from the symbol when omitted")
    direction: Literal["long", "short"] = "long"
    entry_date: str = Field(..., description="YYYY-MM-DD, today or earlier")
    entry_price: Optional[float] = Field(None, gt=0, description="omitted = that day's close")
    invalid: Optional[float] = Field(None, gt=0, description="stop-loss level")
    target: Optional[float] = Field(None, gt=0, description="take-profit level")
    note: Optional[str] = Field(None, max_length=500)


class ClosePositionRequest(BaseModel):
    exit_price: float = Field(..., gt=0)
    exit_date: str = Field(..., description="YYYY-MM-DD")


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


class TradePlanRequest(BaseModel):
    """One symbol, one timeframe, one strategy -> one AI trade plan."""

    symbol: str = Field(..., min_length=1, max_length=20, description="e.g. AAPL / BTC-USD / 2330.TW")
    market: Optional[str] = Field(None, description="us | crypto | tw; guessed from the symbol when omitted")
    interval: Timeframe = Field("1d", description="bar size the plan is built on")
    strategy: str = Field("trend_following", description="strategy file name under prompts/")
    model: Optional[str] = Field(None, description="opus | sonnet | haiku; defaults to settings")
    data_source: Optional[str] = Field(None, description="defaults to settings.DATA_PROVIDER")
