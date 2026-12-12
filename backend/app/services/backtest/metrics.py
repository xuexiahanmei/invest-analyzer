"""Backtest statistics: per-trade stats and equity-curve stats.

Win rate alone is misleading (a 30% win rate can make money, an 80% one can
lose), so trade stats always come with average win / loss, expectancy and a
bootstrap confidence interval that shows whether the edge could be luck.
All percentages are in percent units (5.0 means 5%).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.services.backtest.engine import Trade

STARTING_CAPITAL = 1.0  # engine equity curves are expressed in units of starting capital
MIN_TRADES_FOR_CI = 10
BOOTSTRAP_REPS = 5000
BOOTSTRAP_SEED = 7


@dataclass(frozen=True)
class TradeStats:
    count: int
    open_count: int
    win_rate_pct: float | None
    avg_win_pct: float | None
    avg_loss_pct: float | None
    payoff_ratio: float | None  # avg win / |avg loss|
    expectancy_pct: float | None  # mean return per trade
    expectancy_ci: tuple[float, float] | None  # 95% bootstrap CI of the mean
    profit_factor: float | None  # gross wins / |gross losses|
    avg_days_held: float | None


@dataclass(frozen=True)
class EquityStats:
    total_return_pct: float
    cagr_pct: float | None
    max_drawdown_pct: float
    volatility_pct: float | None  # annualized
    sharpe: float | None  # annualized, risk-free rate assumed 0
    exposure_pct: float  # share of bars spent in the market


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def bootstrap_mean_ci(values: list[float]) -> tuple[float, float] | None:
    """95% CI of the mean by resampling trades; None when there are too few trades."""
    if len(values) < MIN_TRADES_FOR_CI:
        return None
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    samples = rng.choice(np.asarray(values), size=(BOOTSTRAP_REPS, len(values)), replace=True)
    low, high = np.percentile(samples.mean(axis=1), [2.5, 97.5])
    return float(low), float(high)


def trade_stats(trades: list[Trade]) -> TradeStats:
    returns = [t.return_pct for t in trades]
    wins = [r for r in returns if r > 0]
    losses = [r for r in returns if r <= 0]
    avg_win = _mean(wins)
    avg_loss = _mean(losses)
    gross_loss = -sum(losses)

    return TradeStats(
        count=len(trades),
        open_count=sum(1 for t in trades if t.is_open),
        win_rate_pct=len(wins) / len(returns) * 100 if returns else None,
        avg_win_pct=avg_win,
        avg_loss_pct=avg_loss,
        payoff_ratio=avg_win / -avg_loss if avg_win is not None and avg_loss else None,
        expectancy_pct=_mean(returns),
        expectancy_ci=bootstrap_mean_ci(returns),
        profit_factor=sum(wins) / gross_loss if gross_loss > 0 else None,
        avg_days_held=_mean([t.days_held for t in trades]),
    )


def equity_stats(equity: pd.Series, in_market: pd.Series | None = None) -> EquityStats:
    """Stats for an equity curve in units of starting capital (capital = 1.0).

    in_market=None means always invested (buy & hold).
    """
    growth = equity.iloc[-1] / STARTING_CAPITAL
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    drawdown = equity / equity.cummax() - 1

    returns = equity.pct_change().dropna()
    bars_per_year = len(returns) / years if years > 0 else None
    std = returns.std()
    has_spread = bars_per_year is not None and std > 0

    return EquityStats(
        total_return_pct=(growth - 1) * 100,
        cagr_pct=(growth ** (1 / years) - 1) * 100 if years > 0 else None,
        max_drawdown_pct=drawdown.min() * 100,
        volatility_pct=std * bars_per_year**0.5 * 100 if has_spread else None,
        sharpe=returns.mean() / std * bars_per_year**0.5 if has_spread else None,
        exposure_pct=in_market.mean() * 100 if in_market is not None else 100.0,
    )


def yearly_returns(equity: pd.Series) -> pd.Series:
    """Return per calendar year; the first and last years may be partial."""
    year_end = equity.groupby(equity.index.year).last()
    year_start = year_end.shift(1)
    year_start.iloc[0] = STARTING_CAPITAL
    return (year_end / year_start - 1) * 100
