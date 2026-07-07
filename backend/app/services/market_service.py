"""Market data: fetch US / crypto / TW via yfinance, compute basic indicators,
and format a compact text brief.

Symbols for a market are fetched in a single batched yfinance call instead of
one request per symbol, which is significantly faster once the watchlist has
more than a couple of tickers.

The brief is fed verbatim to the AI so the model reasons only on provided data
instead of recalling prices from memory.
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

MARKET_LABELS = {"us": "美股", "crypto": "加密貨幣", "tw": "台股"}


def _rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rsi = 100 - 100 / (1 + gain / loss)
    # All-gain window: loss == 0 makes rs undefined/inf; RSI is 100 by definition.
    return rsi.mask((loss == 0) & (gain > 0), 100.0)


def _has_close_data(df: pd.DataFrame | None) -> bool:
    """A per-symbol slice is usable only if it exists and has a real Close."""
    return (
        df is not None
        and not df.empty
        and "Close" in df.columns
        and not df["Close"].dropna().empty
    )


def fetch_all(
    symbols: list[str], period_days: int = 120, interval: str = "1d"
) -> dict[str, pd.DataFrame | None]:
    """Fetch OHLCV for every symbol in one batched yfinance call, then split per symbol.

    A single request for the whole watchlist is much faster than downloading
    each symbol one at a time. yfinance's return shape depends on how many
    tickers were requested: multiple tickers come back with MultiIndex
    columns (level 0 = ticker), while a single ticker may come back with
    flat columns. Both shapes are normalized here so callers always get a
    plain per-symbol DataFrame.

    A symbol that's missing from the response, empty, or has an all-NaN
    Close column maps to None instead of failing the whole batch — e.g. a
    mistyped ticker shouldn't prevent the rest of the watchlist from being
    analyzed.
    """
    if not symbols:
        return {}

    data = yf.download(
        symbols,
        period=f"{period_days}d",
        interval=interval,
        auto_adjust=True,
        progress=False,
        group_by="ticker",
        threads=True,
    )

    if data is None or data.empty:
        return {sym: None for sym in symbols}

    is_multi = isinstance(data.columns, pd.MultiIndex)
    tickers_present = set(data.columns.get_level_values(0)) if is_multi else set()

    result: dict[str, pd.DataFrame | None] = {}
    for sym in symbols:
        if is_multi:
            sub = data[sym] if sym in tickers_present else None
        else:
            # Flat columns only happen when a single ticker was requested.
            sub = data if len(symbols) == 1 else None
        result[sym] = sub if _has_close_data(sub) else None
    return result


def _fmt(x) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    if v != v:  # NaN
        return "—"
    if abs(v) >= 1000:
        return f"{v:,.2f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.4f}"


def summarize_symbol(symbol: str, df: pd.DataFrame) -> str:
    close = df["Close"].dropna()
    if close.empty:
        return f"### {symbol}\n(no data)\n"

    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    rsi = _rsi(close)
    last = close.iloc[-1]
    prev = close.iloc[-2] if len(close) > 1 else last
    chg = (last / prev - 1) * 100 if prev else 0.0
    hi = close.tail(60).max()
    lo = close.tail(60).min()
    recent = ", ".join(_fmt(v) for v in close.tail(10))

    return "\n".join(
        [
            f"### {symbol}",
            f"- 最新收盤:{_fmt(last)}（較前一根 {chg:+.2f}%）",
            f"- SMA20 / SMA50:{_fmt(sma20.iloc[-1])} / {_fmt(sma50.iloc[-1])}",
            f"- RSI(14):{_fmt(rsi.iloc[-1])}",
            f"- 近60根 高/低:{_fmt(hi)} / {_fmt(lo)}",
            f"- 近10根收盤:{recent}",
            "",
        ]
    )


def build_market_brief(
    market: str, symbols: list[str], period_days: int = 120, interval: str = "1d"
) -> str:
    label = MARKET_LABELS.get(market, market)
    blocks = [f"# {label}市場數據（interval={interval}，近 {period_days} 日）\n"]
    missing: list[str] = []
    data = fetch_all(symbols, period_days, interval)
    for sym in symbols:
        df = data.get(sym)
        if df is None:
            missing.append(sym)
            continue
        blocks.append(summarize_symbol(sym, df))
    if missing:
        blocks.append(f"\n> 注意:以下標的抓不到資料,已略過:{', '.join(missing)}")
    return "\n".join(blocks)
