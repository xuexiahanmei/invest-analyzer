"""Backtest use case for the API: load one symbol, run strategies, shape chart data.

The CLI (backend/backtest.py) and this service share the same building blocks
in services/backtest/; this module only adds input checks and turns the
results into chart-ready JSON (bars, equity curves, trades).
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import date

import pandas as pd

from app.core.config import get_settings
from app.exceptions import AppError, BadRequestError, UpstreamError
from app.services.backtest import report, runner
from app.services.backtest.data import attach_chips, load_from_provider
from app.services.backtest.engine import Trade
from app.services.backtest.runner import BacktestResult
from app.services.backtest.strategies import STRATEGIES, Strategy, get_strategy


def _strategy_info(s: Strategy) -> dict:
    return {
        "name": s.name,
        "label": s.label,
        "description": s.description,
        "required_columns": list(s.required_columns),
    }


def list_strategies() -> list[dict]:
    return [_strategy_info(s) for s in STRATEGIES.values()]


def _day(ts: pd.Timestamp) -> str:
    return f"{ts:%Y-%m-%d}"


def _series(values: pd.Series) -> list[dict]:
    return [{"time": _day(ts), "value": float(v)} for ts, v in values.items()]


def _bars(bars: pd.DataFrame) -> list[dict]:
    # Some sources lack High/Low; fall back to the open/close range so candles still draw.
    high = bars["High"] if "High" in bars else bars[["Open", "Close"]].max(axis=1)
    low = bars["Low"] if "Low" in bars else bars[["Open", "Close"]].min(axis=1)
    volume = bars["Volume"] if "Volume" in bars else pd.Series(float("nan"), index=bars.index)
    return [
        {
            "time": _day(ts),
            "open": float(o),
            "high": float(h),
            "low": float(lo),
            "close": float(c),
            "volume": None if pd.isna(v) else float(v),
        }
        for ts, o, h, lo, c, v in zip(bars.index, bars["Open"], high, low, bars["Close"], volume)
    ]


def _trade(t: Trade) -> dict:
    return {
        "entry_date": _day(t.entry_date),
        "entry_price": t.entry_price,
        "exit_date": _day(t.exit_date),
        "exit_price": t.exit_price,
        "return_pct": t.return_pct,
        "days_held": t.days_held,
        "is_open": t.is_open,
    }


def _run_out(result: BacktestResult) -> dict:
    trade_stats = asdict(result.trade_stats)
    ci = trade_stats.pop("expectancy_ci")
    trade_stats["expectancy_ci_low"], trade_stats["expectancy_ci_high"] = ci if ci else (None, None)
    return {
        "strategy": _strategy_info(result.strategy),
        "stats": asdict(result.strategy_stats),
        "trade_stats": trade_stats,
        "trades": [_trade(t) for t in result.trades],
        "equity": _series(result.equity),
        "yearly": [
            {"year": int(year), "strategy": float(row["strategy"]), "benchmark": float(row["benchmark"])}
            for year, row in result.yearly.iterrows()
        ],
        "interpretation": report.interpretation(result),
    }


def run(
    symbol: str,
    strategy_names: list[str],
    start: date | None = None,
    end: date | None = None,
    cost: float = runner.DEFAULT_COST,
    data_source: str | None = None,
) -> dict:
    """Backtest one symbol; the result matches schemas.response.BacktestResponse."""
    if start and end and start >= end:
        raise BadRequestError("起日必須早於迄日")
    strategies = [get_strategy(name) for name in dict.fromkeys(strategy_names)]  # dedupe, keep order
    symbol = symbol.strip().upper()
    source = data_source or get_settings().data_provider

    try:
        data = load_from_provider(symbol, source, start, max(s.warmup_bars for s in strategies))
    except AppError:
        raise
    except Exception as e:  # noqa: BLE001 -- surface network / parsing failures as a readable 502
        raise UpstreamError(f"抓取 {symbol} 的資料失敗:{e}") from e
    data = attach_chips(data, {c for s in strategies for c in s.required_columns})

    results = runner.compare(data, [s.name for s in strategies], start, end, cost)
    first = results[0]  # every result shares the window, notes and warnings
    window = data.bars.loc[first.start : first.end]
    return {
        "symbol": data.symbol,
        "source": data.source,
        "start": _day(first.start),
        "end": _day(first.end),
        "cost": cost,
        "notes": first.notes,
        "warnings": first.warnings,
        "bars": _bars(window),
        "benchmark_stats": asdict(first.benchmark_stats),
        "benchmark_equity": _series(first.benchmark),
        "runs": [_run_out(r) for r in results],
    }
