"""FMP (Financial Modeling Prep) provider: REST calls via `requests`.

Covers US stocks and crypto through FMP's "stable" API (the older /api/v3
routes are only open to accounts that already used them). The free tier has no
batch-quote endpoint, so symbols are requested one at a time (this is
comparatively slow for large watchlists, but the free tier's ~250 requests/day
is the real constraint anyway).
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests

from app.core.config import get_settings
from app.exceptions import UpstreamError
from app.services.providers.base import Provider

_BASE_URL = "https://financialmodelingprep.com/stable"

# Interval -> FMP intraday resolution path segment.
_INTRADAY_RES = {
    "4h": "4hour",
    "1h": "1hour",
    "30m": "30min",
    "15m": "15min",
    "5m": "5min",
    "1m": "1min",
}


def _fmp_symbol(market: str, symbol: str) -> str:
    """yfinance-style "BTC-USD" -> FMP's "BTCUSD"; other markets pass through."""
    if market == "crypto":
        return symbol.replace("-", "")
    return symbol


def _raise_for_status(resp) -> None:
    if resp.status_code in (401, 403):
        raise UpstreamError("FMP 認證失敗或額度用盡,請檢查 .env 的 FMP_API_KEY")
    if resp.status_code == 429:
        raise UpstreamError("FMP 免費方案限 250 次/日,已達速率限制,請稍後再試")
    if resp.status_code != 200:
        text = (resp.text or "")[:300]
        raise UpstreamError(f"FMP API 錯誤(status={resp.status_code}):{text}")


def _rows_to_df(rows: list[dict]) -> pd.DataFrame:
    """Normalize FMP's {date,open,high,low,close,volume} rows to the common shape.

    FMP returns rows newest-first; sort_index() both fixes the order and
    reverses it to the ascending order the rest of the app expects.
    """
    df = pd.DataFrame(rows)
    df = df.rename(
        columns={
            "date": "Date", "open": "Open", "high": "High",
            "low": "Low", "close": "Close", "volume": "Volume",
        }
    )
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    return df[["Open", "High", "Low", "Close", "Volume"]]


def _fetch(symbol: str, interval: str, period_days: int) -> pd.DataFrame | None:
    """One symbol's bars, or None when FMP doesn't know the symbol.

    The API key travels in the query string, and requests quotes the full URL in
    its exception messages. Connection errors are therefore replaced rather than
    chained (`from None`): the message is stored in the database, shown in the
    UI and logged, and must never contain the key.
    """
    path = "historical-price-eod/full" if interval == "1d" else f"historical-chart/{_INTRADAY_RES[interval]}"
    today = date.today()
    params = {
        "symbol": symbol,
        "from": (today - timedelta(days=period_days)).isoformat(),
        "to": today.isoformat(),
        "apikey": get_settings().fmp_api_key,
    }
    try:
        resp = requests.get(f"{_BASE_URL}/{path}", params=params, timeout=30)
    except requests.RequestException:
        raise UpstreamError("FMP 連線失敗,請稍後再試") from None
    if resp.status_code == 404:
        return None
    _raise_for_status(resp)

    rows = resp.json()
    return _rows_to_df(rows) if rows else None


class FMPProvider(Provider):
    name = "fmp"
    label = "FMP(需金鑰,美股+加密)"
    supported_markets = {"us", "crypto"}
    supported_intervals = {"1d", *_INTRADAY_RES.keys()}

    def is_ready(self) -> bool:
        return bool(get_settings().fmp_api_key)

    def fetch_all(
        self, market: str, symbols: list[str], period_days: int = 120, interval: str = "1d"
    ) -> dict[str, pd.DataFrame | None]:
        if not symbols:
            return {}

        return {
            sym: _fetch(_fmp_symbol(market, sym), interval, period_days) for sym in symbols
        }
