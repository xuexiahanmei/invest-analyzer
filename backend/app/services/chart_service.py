"""Single-symbol OHLCV for the trade-plan page: fetch, clean, and shape it for
lightweight-charts.

trade_plan_service builds its AI brief from the same load_bars() output, so the
chart shows exactly the bars the model reasoned on.
"""
from __future__ import annotations

import pandas as pd

from app.exceptions import AppError, BadRequestError, UpstreamError
from app.services import analysis_service, market_service
from app.services.providers.base import Provider

# Days of history requested per timeframe (the provider's period_days): enough
# bars for SMA200 (plus its slope) on daily and longer bars, and inside
# yfinance's intraday limits (15m: last 60 days, 1h: last 730 days).
LOOKBACK_DAYS: dict[str, int] = {
    "15m": 30,
    "1h": 90,
    "1d": 400,
    "1wk": 365 * 5,
    "1mo": 365 * 20,
}
INTRADAY = {"15m", "1h"}

# Bars are shown in the exchange's local time; crypto trades around the clock, so UTC.
_MARKET_TZ = {"us": "America/New_York", "tw": "Asia/Taipei", "crypto": "UTC"}


def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def resolve_market(symbol: str, market: str | None) -> str:
    """Use the given market, or guess it from the ticker (BTC-USD -> crypto, 2330.TW -> tw)."""
    market = market or market_service.guess_market(symbol)
    if market not in market_service.MARKET_LABELS:
        available = ", ".join(market_service.MARKET_LABELS)
        raise BadRequestError(f"未知的市場 '{market}'。可用市場:{available}")
    return market


def load_bars(
    symbol: str, market: str, interval: str, provider: Provider, period_days: int | None = None
) -> pd.DataFrame:
    """Fetch and clean one symbol's bars; the index is naive exchange-local time.

    period_days defaults to the timeframe's LOOKBACK_DAYS.
    """
    try:
        frames = provider.fetch_all(market, [symbol], period_days or LOOKBACK_DAYS[interval], interval)
    except AppError:
        raise
    except Exception as e:  # noqa: BLE001 -- network / parsing failures become a readable 502
        raise UpstreamError(f"抓取 {symbol} 的資料失敗:{e}") from e

    df = frames.get(symbol)
    if df is not None:
        df = _clean(df, market)
    if df is None or df.empty:
        raise BadRequestError(
            f"抓不到 {symbol} 的 {interval} 資料,請確認代號(台股如 2330.TW、加密如 BTC-USD)"
        )
    return df


def _clean(df: pd.DataFrame, market: str) -> pd.DataFrame:
    """Drop unusable rows, fill missing Open/High/Low, and move to exchange-local time."""
    df = df[df["Close"].notna() & (df["Close"] > 0)].copy()
    # Some sources lack (or have gaps in) Open/High/Low; the close keeps candles drawable.
    for col in ("Open", "High", "Low"):
        df[col] = df[col].fillna(df["Close"]) if col in df.columns else df["Close"]

    index = pd.DatetimeIndex(df.index)
    if index.tz is not None:
        index = index.tz_convert(_MARKET_TZ[market]).tz_localize(None)
    df.index = index
    # lightweight-charts needs strictly ascending, unique times.
    return df[~df.index.duplicated(keep="last")].sort_index()


def bar_time(ts: pd.Timestamp, interval: str) -> str | int:
    """Chart time: a date string for daily+ bars, Unix seconds for intraday bars.

    The index is naive local time and pandas reads a naive Timestamp as UTC,
    so the chart (which displays UTC) shows the exchange's wall-clock time.
    """
    if interval in INTRADAY:
        return int(pd.Timestamp(ts).timestamp())
    return f"{pd.Timestamp(ts):%Y-%m-%d}"


def bar_label(ts: pd.Timestamp, interval: str) -> str:
    """Human-readable bar time, e.g. for "data as of" captions."""
    return f"{pd.Timestamp(ts):%Y-%m-%d %H:%M}" if interval in INTRADAY else f"{pd.Timestamp(ts):%Y-%m-%d}"


def bars_payload(df: pd.DataFrame, interval: str) -> list[dict]:
    volume = df["Volume"] if "Volume" in df.columns else pd.Series(float("nan"), index=df.index)
    return [
        {
            "time": bar_time(ts, interval),
            "open": float(o),
            "high": float(h),
            "low": float(lo),
            "close": float(c),
            "volume": None if pd.isna(v) else float(v),
        }
        for ts, o, h, lo, c, v in zip(df.index, df["Open"], df["High"], df["Low"], df["Close"], volume)
    ]


def latest_change_pct(df: pd.DataFrame) -> float | None:
    """Latest close vs the previous bar's close, in percent."""
    close = df["Close"]
    if len(close) < 2:
        return None
    return round(float(close.iloc[-1] / close.iloc[-2] - 1) * 100, 2)


def chart(symbol: str, interval: str, market: str | None = None, data_source: str | None = None) -> dict:
    """Bars for one symbol; the result matches schemas.response.ChartResponse."""
    symbol = normalize_symbol(symbol)
    market = resolve_market(symbol, market)
    provider = analysis_service.resolve_provider(data_source, market, interval)
    df = load_bars(symbol, market, interval, provider)
    return {
        "symbol": symbol,
        "market": market,
        "interval": interval,
        "source": provider.name,
        "bars": bars_payload(df, interval),
        "last_close": float(df["Close"].iloc[-1]),
        "change_pct": latest_change_pct(df),
    }
