"""Market data: compute selected indicators from provider OHLCV data and
format a compact text brief, together with the context price bars can't show
(earnings date, Taiwan chips, macro releases -- see market_context).

Fetching itself is delegated to a pluggable `services.providers.Provider`
(yfinance / Alpaca / FMP) chosen by the caller; this module only knows how
to turn a DataFrame into indicators and text, not how to fetch one.

Indicator math lives in `services.indicators` as a registry; the caller
picks which entries to include (checkboxes on the dashboard / schedule page)
and this module only assembles the lines. The brief is fed verbatim to the AI
so the model reasons only on provided data instead of recalling prices
from memory.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from app.exceptions import UpstreamError
from app.services import indicators, market_context
from app.services.indicators import _fmt
from app.services.providers.base import Provider
from app.services.timeframes import LOOKBACK_DAYS

MARKET_LABELS = {"us": "美股", "crypto": "加密貨幣", "tw": "台股"}

_CONTEXT_WORKERS = 5  # parallel per-symbol context lookups (each is one to three requests)


def guess_market(symbol: str) -> str:
    """Infer the market from a yfinance-style ticker (needed by Alpaca / FMP)."""
    upper = symbol.upper()
    if upper.endswith("-USD"):
        return "crypto"
    if upper.endswith((".TW", ".TWO")):
        return "tw"
    return "us"


def summarize_symbol(
    symbol: str,
    df: pd.DataFrame,
    selected: list[str] | None = None,
    context: list[str] | None = None,
) -> str:
    """One symbol's brief block: price context plus the selected indicators.

    The latest close and recent closes are always present (the AI needs raw
    price context no matter the strategy); `selected` picks the indicator
    lines in between, defaulting to the registry defaults. `context` holds
    ready-made lines from market_context, appended at the end.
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
    lines.extend(context or [])
    lines.append("")
    return "\n".join(lines)


def build_market_brief(
    market: str,
    symbols: list[str],
    period_days: int = LOOKBACK_DAYS["1d"],
    interval: str = "1d",
    *,
    provider: Provider,
    selected_indicators: list[str] | None = None,
) -> str:
    """The brief for a whole request: one block per symbol, then the macro releases.

    Symbols without data are listed in a note; when none has data (typically no
    network) this raises instead, so no AI call is spent on an empty brief.
    """
    label = MARKET_LABELS.get(market, market)
    blocks = [
        f"# {label}市場數據（來源={provider.name}，interval={interval}，近 {period_days} 日）\n"
    ]
    data = provider.fetch_all(market, symbols, period_days, interval)
    usable = [sym for sym in symbols if data.get(sym) is not None]
    missing = [sym for sym in symbols if data.get(sym) is None]
    if not usable:
        raise UpstreamError(
            f"抓不到任何標的的資料({', '.join(missing)}):"
            "可能是代號錯誤、回看天數太長(分鐘線只有近期的)、網路問題,或資料來源暫時限流"
        )

    with ThreadPoolExecutor(_CONTEXT_WORKERS) as pool:
        contexts = list(pool.map(lambda sym: market_context.symbol_lines(sym, market), usable))
    for sym, context in zip(usable, contexts):
        blocks.append(summarize_symbol(sym, data[sym], selected_indicators, context))
    blocks.append(market_context.macro_section(market))
    if missing:
        blocks.append(f"\n> 注意:以下標的抓不到資料,已略過:{', '.join(missing)}")
    return "\n".join(blocks)
