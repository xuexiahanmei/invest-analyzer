"""Backtest CLI: run rule-based strategies over historical daily bars.

Examples (from backend/):
    python backtest.py SPY
    python backtest.py SPY QQQ 2330.TW --start 2005-01-01
    python backtest.py SPY --strategy all                  # every strategy, same window
    python backtest.py AAPL --strategy breakout,volume_breakout
    python backtest.py --csv my_prices.csv --trades
    python backtest.py --list
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from app.core.config import get_settings
from app.exceptions import AppError
from app.services.backtest import report, runner
from app.services.backtest.data import PriceData, attach_chips, load_csv, load_from_provider
from app.services.backtest.strategies import STRATEGIES, get_strategy


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="用歷史日線回測規則策略,輸出勝率、期望值、回撤,並和買進持有比較。"
    )
    parser.add_argument("symbols", nargs="*", help="代號,如 SPY / 2330.TW / BTC-USD")
    parser.add_argument("--csv", action="append", default=[], metavar="PATH",
                        help="改用自己的 CSV(需 Date、Close 欄位;Open/High/Low/Volume/Adj Close 選填),可重複指定")
    parser.add_argument("--strategy", default="trend_200ma",
                        help="策略名稱,多個用逗號分隔,或 all 跑全部(--list 查看)")
    parser.add_argument("--start", type=date.fromisoformat, help="回測起日 YYYY-MM-DD(預設:資料最早可用日)")
    parser.add_argument("--end", type=date.fromisoformat, help="回測迄日 YYYY-MM-DD(預設:最新)")
    parser.add_argument("--cost", type=float, default=runner.DEFAULT_COST,
                        help=f"每邊交易成本,小數(預設 {runner.DEFAULT_COST} = 0.1%%)")
    parser.add_argument("--source", help="資料來源 yfinance / alpaca / fmp(預設:.env 的 DATA_PROVIDER)")
    parser.add_argument("--trades", action="store_true", help="附上每筆交易明細")
    parser.add_argument("--out", type=Path, help="同時把報告存成這個 Markdown 檔")
    parser.add_argument("--list", action="store_true", help="列出可用策略後結束")
    return parser.parse_args(argv)


def _strategy_names(arg: str) -> list[str]:
    if arg.strip().lower() == "all":
        return list(STRATEGIES)
    return [name.strip() for name in arg.split(",") if name.strip()]


def _load(args: argparse.Namespace, warmup_bars: int) -> list[PriceData | str]:
    """Load every requested dataset; a failure becomes an error string, not an exit."""
    source = args.source or get_settings().data_provider
    loaded: list[PriceData | str] = []
    for path in args.csv:
        try:
            loaded.append(load_csv(path))
        except AppError as e:
            loaded.append(f"{path}:{e.message}")
    for symbol in args.symbols:
        try:
            loaded.append(load_from_provider(symbol, source, args.start, warmup_bars))
        except AppError as e:
            loaded.append(f"{symbol}:{e.message}")
        except Exception as e:  # noqa: BLE001 -- a network error on one symbol must not sink the rest
            loaded.append(f"{symbol}:抓取資料失敗({e})")
    return loaded


def main(argv: list[str] | None = None) -> int:
    # Keep Chinese output intact when output is redirected to a file on Windows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = _parse_args(argv)

    if args.list:
        for s in STRATEGIES.values():
            print(f"{s.name}:{s.label} — {s.description}")
        return 0
    if not args.symbols and not args.csv:
        print("請給代號(如 SPY)或 --csv 檔案;用 -h 看說明。", file=sys.stderr)
        return 2
    names = _strategy_names(args.strategy)
    try:
        strategies = [get_strategy(name) for name in names]
        warmup_bars = max(s.warmup_bars for s in strategies)
    except (AppError, ValueError) as e:  # ValueError: empty strategy list
        print(getattr(e, "message", "請指定至少一個策略"), file=sys.stderr)
        return 2
    required_columns = {c for s in strategies for c in s.required_columns}

    reports: list[str] = []
    results: list[runner.BacktestResult] = []
    errors: list[str] = []
    for item in _load(args, warmup_bars):
        if isinstance(item, str):
            errors.append(item)
            continue
        try:
            item = attach_chips(item, required_columns)
            item_results = runner.compare(item, names, args.start, args.end, args.cost)
        except AppError as e:
            errors.append(f"{item.symbol}:{e.message}")
            continue
        results += item_results
        reports += [report.format_report(r, show_trades=args.trades) for r in item_results]

    if len(results) > 1:
        reports.append(report.format_summary(results))
    text = "\n---\n\n".join(reports)
    if text:
        print(text)
    if args.out and text:
        args.out.write_text(text, encoding="utf-8")
        print(f"報告已存到 {args.out.resolve()}")
    for err in errors:
        print(f"[失敗] {err}", file=sys.stderr)
    return 1 if errors and not results else 0


if __name__ == "__main__":
    sys.exit(main())
