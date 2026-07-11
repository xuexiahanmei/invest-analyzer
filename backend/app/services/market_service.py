"""Market data: compute basic indicators from provider OHLCV data and format
a compact text brief.

Fetching itself is delegated to a pluggable `services.providers.Provider`
(yfinance / Alpaca / FMP) chosen by the caller; this module only knows how
to turn a DataFrame into indicators and text, not how to fetch one.

The brief is fed verbatim to the AI so the model reasons only on provided data
instead of recalling prices from memory.
"""
from __future__ import annotations

import pandas as pd

from app.services.providers.base import Provider

MARKET_LABELS = {"us": "美股", "crypto": "加密貨幣", "tw": "台股"}


def _rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rsi = 100 - 100 / (1 + gain / loss)
    # All-gain window: loss == 0 makes rs undefined/inf; RSI is 100 by definition.
    return rsi.mask((loss == 0) & (gain > 0), 100.0)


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
    sma200 = close.rolling(200).mean()
    # SMA200 slope over ~1 trading month; needs 200+20 bars, else "—".
    s200_now = sma200.iloc[-1]
    s200_ref = sma200.iloc[-21] if len(sma200) >= 221 else float("nan")
    if pd.isna(s200_now) or pd.isna(s200_ref):
        s200_dir = "—"
    elif s200_now > s200_ref * 1.001:
        s200_dir = "上升"
    elif s200_now < s200_ref * 0.999:
        s200_dir = "下降"
    else:
        s200_dir = "走平"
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
            f"- SMA200:{_fmt(s200_now)}（方向:{s200_dir}）",
            f"- RSI(14):{_fmt(rsi.iloc[-1])}",
            f"- 近60根 高/低:{_fmt(hi)} / {_fmt(lo)}",
            f"- 近10根收盤:{recent}",
            "",
        ]
    )


def build_market_brief(
    market: str,
    symbols: list[str],
    period_days: int = 120,
    interval: str = "1d",
    *,
    provider: Provider,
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
        blocks.append(summarize_symbol(sym, df))
    if missing:
        blocks.append(f"\n> 注意:以下標的抓不到資料,已略過:{', '.join(missing)}")
    return "\n".join(blocks)
