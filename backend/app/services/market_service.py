"""Market data: fetch US / crypto / TW via yfinance, compute basic indicators,
and format a compact text brief.

The brief is fed verbatim to the AI so the model reasons only on provided data
instead of recalling prices from memory.
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

MARKET_LABELS = {"us": "美股", "crypto": "加密貨幣", "tw": "台股"}


def _flatten(df: pd.DataFrame) -> pd.DataFrame:
    """yfinance sometimes returns MultiIndex columns; flatten to a single level."""
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)
    return df


def _rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, pd.NA)
    return 100 - (100 / (1 + rs))


def fetch_one(symbol: str, period_days: int = 120, interval: str = "1d") -> pd.DataFrame | None:
    df = yf.download(
        symbol,
        period=f"{period_days}d",
        interval=interval,
        auto_adjust=True,
        progress=False,
    )
    if df is None or df.empty:
        return None
    return _flatten(df)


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
    for sym in symbols:
        df = fetch_one(sym, period_days, interval)
        if df is None:
            missing.append(sym)
            continue
        blocks.append(summarize_symbol(sym, df))
    if missing:
        blocks.append(f"\n> 注意:以下標的抓不到資料,已略過:{', '.join(missing)}")
    return "\n".join(blocks)
