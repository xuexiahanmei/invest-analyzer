"""Backtest orchestration: signals -> evaluation window -> simulation -> stats.

Signals are computed on the full history (including the warm-up before the
requested start), then both the strategy and the buy-and-hold benchmark are
evaluated over the same window, so the comparison is like-for-like.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from app.exceptions import BadRequestError
from app.services.backtest import metrics
from app.services.backtest.data import (
    COLUMN_LABELS,
    PriceData,
    column_available,
    implausible_move_warnings,
)
from app.services.backtest.engine import Trade, buy_and_hold, simulate
from app.services.backtest.strategies import Strategy, get_strategy
from app.services.tw_chips import CHIP_COLUMNS

DEFAULT_COST = 0.001  # 0.1% per side: commission + slippage for liquid ETFs


@dataclass
class BacktestResult:
    symbol: str
    strategy: Strategy
    source: str
    start: pd.Timestamp
    end: pd.Timestamp
    cost: float
    notes: list[str]
    warnings: list[str]  # data-quality problems found while loading
    trades: list[Trade]
    trade_stats: metrics.TradeStats
    strategy_stats: metrics.EquityStats
    benchmark_stats: metrics.EquityStats
    yearly: pd.DataFrame  # columns: strategy / benchmark, index: year
    equity: pd.Series  # strategy equity per bar, starting capital = 1.0
    benchmark: pd.Series  # buy-and-hold equity over the same bars


def _ready_position(bars: pd.DataFrame, strategy: Strategy) -> int:
    """Position of the first bar where the strategy's data is warmed up."""
    first_data = max(
        (bars.index.get_loc(bars[c].first_valid_index()) for c in strategy.required_columns),
        default=0,
    )
    return first_data + strategy.warmup_bars


def _unavailable_reason(bars: pd.DataFrame, strategy: Strategy) -> str | None:
    """Why this strategy can't run on these bars, or None if it can."""
    missing = [c for c in strategy.required_columns if not column_available(bars, c)]
    if missing:
        labels = "、".join(COLUMN_LABELS.get(c, c) for c in missing)
        hint = "(三大法人、融資融券只有台股,由 FinMind 提供)" if set(missing) & set(CHIP_COLUMNS) else ""
        return f"沒有{labels}資料{hint}"
    needed = _ready_position(bars, strategy) + 2
    if len(bars) < needed:
        return f"只有 {len(bars)} 根 K 棒,至少需要 {needed} 根"
    return None


def run(
    data: PriceData,
    strategy_name: str,
    start: date | None = None,
    end: date | None = None,
    cost: float = DEFAULT_COST,
) -> BacktestResult:
    return compare(data, [strategy_name], start, end, cost)[0]


def compare(
    data: PriceData,
    strategy_names: list[str],
    start: date | None = None,
    end: date | None = None,
    cost: float = DEFAULT_COST,
) -> list[BacktestResult]:
    """Run several strategies on one dataset over the SAME window.

    Strategies whose required data is missing (e.g. chip columns for a US
    stock) are skipped with a note; if none can run, BadRequestError explains why.
    The window opens once every remaining strategy has warmed-up data, so they
    (and the buy-and-hold benchmark) are all measured on identical bars.
    """
    bars = data.bars
    notes = list(data.notes)
    strategies: list[Strategy] = []
    skipped: list[str] = []
    for strategy in (get_strategy(name) for name in strategy_names):
        reason = _unavailable_reason(bars, strategy)
        if reason:
            skipped.append(f"{strategy.name}:{reason}")
        else:
            strategies.append(strategy)
    if not strategies:
        raise BadRequestError(f"{data.symbol} 無法回測(" + ";".join(skipped) + ")")
    notes += [f"略過 {item}" for item in skipped]

    window_start = bars.index[max(_ready_position(bars, s) for s in strategies)]
    if start is not None:
        window_start = max(window_start, pd.Timestamp(start))
        if window_start > pd.Timestamp(start):
            notes.append(f"受資料起點與指標暖身限制,回測從 {window_start:%Y-%m-%d} 開始")
    for column in sorted({c for s in strategies for c in s.required_columns}):
        first_day = bars[column].first_valid_index()
        if first_day > bars.index[0]:
            notes.append(f"{COLUMN_LABELS.get(column, column)}資料從 {first_day:%Y-%m-%d} 開始")
    in_window = bars.index >= window_start
    if end is not None:
        in_window &= bars.index <= pd.Timestamp(end)

    window_bars = bars[in_window]
    if len(window_bars) < 2:
        raise BadRequestError(f"{data.symbol} 在指定區間內的資料不足")

    warnings = implausible_move_warnings(
        bars, data.market, since=window_bars.index[0], until=window_bars.index[-1]
    )
    benchmark = buy_and_hold(window_bars, cost)
    benchmark_stats = metrics.equity_stats(benchmark)
    benchmark_yearly = metrics.yearly_returns(benchmark)

    results = []
    for strategy in strategies:
        # Signals use the full history so indicators are warm when the window opens.
        target = strategy.signal(bars)
        sim = simulate(window_bars, target[in_window], cost)
        results.append(
            BacktestResult(
                symbol=data.symbol,
                strategy=strategy,
                source=data.source,
                start=window_bars.index[0],
                end=window_bars.index[-1],
                cost=cost,
                notes=notes,
                warnings=warnings,
                trades=sim.trades,
                trade_stats=metrics.trade_stats(sim.trades),
                strategy_stats=metrics.equity_stats(sim.equity, sim.in_market),
                benchmark_stats=benchmark_stats,
                yearly=pd.DataFrame(
                    {"strategy": metrics.yearly_returns(sim.equity), "benchmark": benchmark_yearly}
                ),
                equity=sim.equity,
                benchmark=benchmark,
            )
        )
    return results
