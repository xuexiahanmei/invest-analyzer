"""Market data: compute selected indicators from provider OHLCV data and
format a compact text brief.

Fetching itself is delegated to a pluggable `services.providers.Provider`
(yfinance / Alpaca / FMP) chosen by the caller; this module only knows how
to turn a DataFrame into indicators and text, not how to fetch one.

Indicator math lives in `services.indicators` as a registry; the caller
picks which entries to include (frontend checkboxes / schedule.yaml) and
this module only assembles the lines. The brief is fed verbatim to the AI
so the model reasons only on provided data instead of recalling prices
from memory.
"""
from __future__ import annotations

import pandas as pd

from app.services import indicators
from app.services.indicators import _fmt
from app.services.providers.base import Provider

MARKET_LABELS = {"us": "美股", "crypto": "加密貨幣", "tw": "台股"}


def guess_market(symbol: str) -> str:
    """Infer the market from a yfinance-style ticker (needed by Alpaca / FMP)."""
    upper = symbol.upper()
    if upper.endswith("-USD"):
        return "crypto"
    if upper.endswith((".TW", ".TWO")):
        return "tw"
    return "us"


def summarize_symbol(symbol: str, df: pd.DataFrame, selected: list[str] | None = None) -> str:
    """One symbol's brief block: price context plus the selected indicators.

    The latest close and recent closes are always present (the AI needs raw
    price context no matter the strategy); `selected` picks the indicator
    lines in between, defaulting to the registry defaults.
    """
    close = df["Close"].dropna()
    if close.empty:
        return f"### {symbol}\n(no data)\n"

    last = close.iloc[-1]
    prev = close.iloc[-2] if len(close) > 1 else last
    chg = (last / prev - 1) * 100 if prev else 0.0
    recent = ", ".join(_fmt(v) for v in close.tail(10))

    lines = [
        f"### {symbol}",
        f"- 最新收盤:{_fmt(last)}（較前一根 {chg:+.2f}%）",
    ]
    for ind in indicators.resolve(selected):
        lines.extend(ind.compute(df, close))
    lines.append(f"- 近10根收盤:{recent}")
    lines.append("")
    return "\n".join(lines)


def build_market_brief(
    market: str,
    symbols: list[str],
    period_days: int = 120,
    interval: str = "1d",
    *,
    provider: Provider,
    selected_indicators: list[str] | None = None,
) -> str:
    label = MARKET_LABELS.get(market, market)
    blocks = [
        f"# {label}市場數據（來源={provider.name}，interval={interval}，近 {period_days} 日）\n"
    ]
    missing: list[str] = []
    data = provider.fetch_all(market, symbols, period_days, interval)
    for sym in symbols:
        df = data.get(sym)
        if df is None:
            missing.append(sym)
            continue
        blocks.append(summarize_symbol(sym, df, selected_indicators))
    if missing:
        blocks.append(f"\n> 注意:以下標的抓不到資料,已略過:{', '.join(missing)}")
    return "\n".join(blocks)
