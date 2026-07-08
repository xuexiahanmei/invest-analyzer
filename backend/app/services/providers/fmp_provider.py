"""FMP (Financial Modeling Prep) provider: REST calls via `requests`.

Covers US stocks and crypto. The free tier has no batch-quote endpoint, so
symbols are requested one at a time (this is comparatively slow for large
watchlists, but the free tier's ~250 requests/day is the real constraint
anyway).
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests

from app.core.config import get_settings
from app.exceptions import UpstreamError
from app.services.providers.base import Provider

_BASE_URL = "https://financialmodelingprep.com/api/v3"

# Interval -> FMP intraday resolution path segment.
_INTRADAY_RES = {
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


def _fetch_daily(symbol: str, period_days: int) -> pd.DataFrame | None:
    key = get_settings().fmp_api_key
    to_date = date.today()
    from_date = to_date - timedelta(days=period_days)
    url = f"{_BASE_URL}/historical-price-full/{symbol}"

    resp = requests.get(
        url,
        params={"from": from_date.isoformat(), "to": to_date.isoformat(), "apikey": key},
        timeout=30,
    )
    if resp.status_code == 404:
        return None
    _raise_for_status(resp)

    rows = (resp.json() or {}).get("historical") or []
    return _rows_to_df(rows) if rows else None


def _fetch_intraday(symbol: str, interval: str) -> pd.DataFrame | None:
    key = get_settings().fmp_api_key
    res = _INTRADAY_RES[interval]
    url = f"{_BASE_URL}/historical-chart/{res}/{symbol}"

    resp = requests.get(url, params={"apikey": key}, timeout=30)
    if resp.status_code == 404:
        return None
    _raise_for_status(resp)

    rows = resp.json() or []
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

        result: dict[str, pd.DataFrame | None] = {}
        for sym in symbols:
            fmp_sym = _fmp_symbol(market, sym)
            if interval == "1d":
                df = _fetch_daily(fmp_sym, period_days)
            else:
                df = _fetch_intraday(fmp_sym, interval)
            result[sym] = df
        return result
