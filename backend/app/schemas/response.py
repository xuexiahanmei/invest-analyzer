"""Response DTOs."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class AnalysisResponse(BaseModel):
    id: int
    market: str
    strategy: str
    symbols: list[str]
    model: str
    cost_usd: Optional[float] = None
    trigger: str
    result: str
    status: str
    error: Optional[str] = None
    data_source: str


class AnalysisListItem(BaseModel):
    id: int
    created_at: str
    market: str
    symbols: str
    strategy: str
    model: str
    cost_usd: Optional[float] = None
    trigger: str
    status: str
    data_source: str


class JobInfo(BaseModel):
    id: str
    next_run: Optional[str] = None
    trigger: str


class StrategyList(BaseModel):
    strategies: list[str]


class DataProviderInfo(BaseModel):
    name: str
    label: str
    ready: bool
    markets: list[str]


class RootInfo(BaseModel):
    app: str
    version: str
    default_model: str
    allowed_models: list[str]
    strategies: list[str]
    markets: list[str]
    data_providers: list[DataProviderInfo]
    default_data_provider: str


class PositionOut(BaseModel):
    id: int
    source: str
    symbol: str
    market: str
    entry_date: str
    entry_price: Optional[float] = None
    confirm: Optional[float] = None
    invalid: Optional[float] = None
    status: str  # open | stopped
    exit_date: Optional[str] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None
    last_price: Optional[float] = None
    last_date: Optional[str] = None
    confirm_touched: bool
    return_pct: Optional[float] = None
    note: Optional[str] = None


class PortfolioSourceStats(BaseModel):
    source: str
    count: int
    avg_return_pct: Optional[float] = None
    win_rate_pct: Optional[float] = None


class PortfolioSummary(BaseModel):
    count: int
    open: int
    stopped: int
    avg_return_pct: Optional[float] = None
    win_rate_pct: Optional[float] = None
    avg_spy_return_pct: Optional[float] = None
    vs_spy_pp: Optional[float] = None
    by_source: list[PortfolioSourceStats]


class PortfolioSnapshot(BaseModel):
    summary: PortfolioSummary
    positions: list[PositionOut]
    refreshed_at: Optional[str] = None
