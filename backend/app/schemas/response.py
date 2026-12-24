"""Response DTOs."""
from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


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


class StrategyList(BaseModel):
    strategies: list[str]


class DataProviderInfo(BaseModel):
    name: str
    label: str
    ready: bool
    markets: list[str]
    intervals: list[str]


class IndicatorInfo(BaseModel):
    name: str
    label: str
    description: str
    default: bool


class RootInfo(BaseModel):
    app: str
    version: str
    default_model: str
    allowed_models: list[str]
    strategies: list[str]
    markets: list[str]
    data_providers: list[DataProviderInfo]
    default_data_provider: str
    indicators: list[IndicatorInfo]


class PositionOut(BaseModel):
    id: int
    source: str
    symbol: str
    market: str
    direction: str  # long | short
    entry_date: str
    entry_price: Optional[float] = None
    confirm: Optional[float] = None
    invalid: Optional[float] = None
    target: Optional[float] = None
    status: str  # open | stopped (stop-loss) | closed (take-profit or by hand)
    exit_date: Optional[str] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None  # invalid | target | manual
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
    closed: int
    avg_return_pct: Optional[float] = None
    win_rate_pct: Optional[float] = None
    avg_spy_return_pct: Optional[float] = None
    vs_spy_pp: Optional[float] = None
    by_source: list[PortfolioSourceStats]


class PortfolioSnapshot(BaseModel):
    summary: PortfolioSummary
    positions: list[PositionOut]
    refreshed_at: Optional[str] = None
    missing_symbols: list[str] = []  # held but no prices found; filled by the refresh endpoint only


# --- backtest ----------------------------------------------------------------
# Dates are "YYYY-MM-DD" strings (lightweight-charts accepts them directly);
# percentages are in percent units (5.0 = 5%); equity is in units of starting capital.


class BacktestStrategyInfo(BaseModel):
    name: str
    label: str
    description: str
    required_columns: list[str]


class BacktestBar(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None


class SeriesPoint(BaseModel):
    time: str
    value: float


class EquityStatsOut(BaseModel):
    total_return_pct: float
    cagr_pct: Optional[float] = None
    max_drawdown_pct: float
    volatility_pct: Optional[float] = None
    sharpe: Optional[float] = None
    exposure_pct: float


class TradeStatsOut(BaseModel):
    count: int
    open_count: int
    win_rate_pct: Optional[float] = None
    avg_win_pct: Optional[float] = None
    avg_loss_pct: Optional[float] = None
    payoff_ratio: Optional[float] = None
    expectancy_pct: Optional[float] = None
    expectancy_ci_low: Optional[float] = None
    expectancy_ci_high: Optional[float] = None
    profit_factor: Optional[float] = None
    avg_days_held: Optional[float] = None


class TradeOut(BaseModel):
    entry_date: str
    entry_price: float
    exit_date: str
    exit_price: float
    return_pct: float
    days_held: int
    is_open: bool


class YearlyReturn(BaseModel):
    year: int
    strategy: float
    benchmark: float


class StrategyRunOut(BaseModel):
    strategy: BacktestStrategyInfo
    stats: EquityStatsOut
    trade_stats: TradeStatsOut
    trades: list[TradeOut]
    equity: list[SeriesPoint]
    yearly: list[YearlyReturn]
    interpretation: list[str]


class BacktestResponse(BaseModel):
    symbol: str
    source: str
    start: str
    end: str
    cost: float
    notes: list[str]
    warnings: list[str]
    bars: list[BacktestBar]
    benchmark_stats: EquityStatsOut
    benchmark_equity: list[SeriesPoint]
    runs: list[StrategyRunOut]


# --- chart & trade plan ------------------------------------------------------
# Bar time is "YYYY-MM-DD" for daily and longer bars, and a Unix timestamp
# (seconds, exchange wall-clock time) for intraday bars -- the two forms
# lightweight-charts accepts.


class ChartBar(BaseModel):
    time: Union[str, int]
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None


class ChartResponse(BaseModel):
    symbol: str
    market: str
    interval: str
    source: str
    bars: list[ChartBar]
    last_close: float
    change_pct: Optional[float] = None  # latest close vs the previous bar's close


class KeyLevel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price: float = Field(..., gt=0)
    label: str = Field(..., description="2-8 字的繁體中文標籤")
    kind: Literal["support", "resistance"]


# The AI's answer. Its JSON schema is passed to `claude -p --json-schema`, so the
# CLI enforces this exact shape before the text reaches us. (Deliberately no
# docstring: it would become the schema's description and be sent to the model.)
class TradePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: Literal["bullish", "bearish", "neutral"]
    entry_type: Literal["market", "limit", "none"]
    confidence: Literal["low", "medium", "high"]
    entry: Optional[float] = Field(..., gt=0)
    stop_loss: Optional[float] = Field(..., gt=0)
    take_profit_1: Optional[float] = Field(..., gt=0)
    take_profit_2: Optional[float] = Field(..., gt=0)
    key_levels: list[KeyLevel] = Field(..., max_length=4)
    reasons: list[str] = Field(..., min_length=1, max_length=5)
    invalidation: str
    summary: str


class TradePlanMetrics(BaseModel):
    """Computed in code from the plan's prices -- never taken from the model."""

    risk_pct: Optional[float] = None  # entry -> stop, as % of entry
    reward_risk: Optional[float] = None  # to the furthest valid target
    reward_risk_tp1: Optional[float] = None
    warnings: list[str]


class PlanOutcomeOut(BaseModel):
    """What happened after a plan, replayed from later bars (see plan_outcome_service)."""

    status: str  # pending | open | closed | expired | neutral | invalid
    filled_at: Optional[str] = None
    fill_price: Optional[float] = None
    tp1_hit: bool
    exit_at: Optional[str] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None  # stop | target | breakeven
    r_multiple: Optional[float] = None  # realized once closed, marked to the last close while open
    last_bar: Optional[str] = None
    evaluated_at: Optional[str] = None


class TradePlanResponse(BaseModel):
    id: int
    created_at: str
    symbol: str
    market: str
    interval: str
    strategy: str
    model: str
    data_source: str
    status: str  # running | succeeded | failed
    error: Optional[str] = None
    cost_usd: Optional[float] = None
    last_close: Optional[float] = None  # latest close in the data the AI saw
    as_of: Optional[str] = None  # time of that bar, for display
    plan: Optional[TradePlan] = None
    metrics: Optional[TradePlanMetrics] = None
    outcome: Optional[PlanOutcomeOut] = None  # None until the scorecard is refreshed


class TradePlanListItem(BaseModel):
    id: int
    created_at: str
    symbol: str
    market: str
    interval: str
    strategy: str
    model: str
    status: str
    direction: Optional[str] = None
    outcome: Optional[str] = None  # PlanOutcomeOut.status
    r_multiple: Optional[float] = None


class ScorecardStats(BaseModel):
    """Outcome counts and closed-trade results for a group of plans (R = the plan's risk)."""

    plans: int
    unevaluated: int  # no outcome yet (not refreshed since, or its bars could not be fetched)
    neutral: int
    invalid: int
    not_filled: int  # limit orders pending or expired
    open: int
    closed: int
    win_rate_pct: Optional[float] = None  # share of closed trades with R > 0
    avg_r: Optional[float] = None  # expectancy per closed trade, in R
    total_r: Optional[float] = None


class ScorecardGroup(ScorecardStats):
    strategy: str
    model: str


class PlanFetchFailure(BaseModel):
    """A plan the refresh had to skip because its bars could not be fetched."""

    plan_id: int
    symbol: str
    reason: str


class PlanScorecard(BaseModel):
    overall: ScorecardStats
    groups: list[ScorecardGroup]  # one per strategy x model
    refreshed_at: Optional[str] = None  # last refresh, even if no outcome changed
    fetch_failures: list[PlanFetchFailure] = []  # filled by the refresh endpoint only


# --- VCP scan ----------------------------------------------------------------


class VcpCandidate(BaseModel):
    """One stock found by the scan: broken out on `day`, or still waiting below its pivot."""

    symbol: str
    name: str
    day: str
    close: float
    pivot: float  # the price to break out of
    stop: float  # for an entry at the close (breakout) or at the pivot (still waiting)
    rs: float  # relative-strength percentile, 0-100
    depths_pct: list[float]  # each contraction's depth in percent, oldest first
    base_bars: int
    volume_ratio: float  # the day's volume over the previous 50-day average


class ScanRun(BaseModel):
    status: str  # running | succeeded | failed
    progress: Optional[str] = None
    error: Optional[str] = None
    created_at: str


class VcpReport(BaseModel):
    run: Optional[ScanRun] = None  # the latest run, whatever its status
    # The rest comes from the last successful run.
    as_of: Optional[str] = None  # the trading day it judged
    finished_at: Optional[str] = None
    universe_size: Optional[int] = None
    setups: list[VcpCandidate]  # waiting below the pivot, closest first
    breakouts: list[VcpCandidate]  # every breakout on record, newest first
