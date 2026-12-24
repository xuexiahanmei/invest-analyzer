"""Alpaca provider: REST calls via `requests` directly (no alpaca-py SDK).

Covers US stocks and crypto. Free (paper) accounts only get the IEX feed for
stocks (settings.alpaca_feed defaults to "iex"); the crypto endpoint has no
feed/adjustment concept. Bars are paginated by Alpaca; a `next_page_token`
means more data is available, and up to 3 extra pages are followed here so a
wide request doesn't silently truncate.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from app.core.config import get_settings
from app.exceptions import UpstreamError
from app.services.providers.base import Provider

_STOCKS_URL = "https://data.alpaca.markets/v2/stocks/bars"
_CRYPTO_URL = "https://data.alpaca.markets/v1beta3/crypto/us/bars"

# Interval -> Alpaca timeframe. supported_intervals is exactly this key set.
_TIMEFRAME = {
    "1d": "1Day",
    "4h": "4Hour",
    "1h": "1Hour",
    "30m": "30Min",
    "15m": "15Min",
    "5m": "5Min",
    "1m": "1Min",
}

# "Follow at most 3 more pages" -> at most 4 requests total per fetch.
_MAX_EXTRA_PAGES = 3


def _headers() -> dict[str, str]:
    settings = get_settings()
    return {
        "APCA-API-KEY-ID": settings.alpaca_api_key,
        "APCA-API-SECRET-KEY": settings.alpaca_secret_key,
    }


def _raise_for_status(resp) -> None:
    if resp.status_code in (401, 403):
        raise UpstreamError("Alpaca 認證失敗,請檢查 .env 的 ALPACA_API_KEY/ALPACA_SECRET_KEY")
    if resp.status_code != 200:
        text = (resp.text or "")[:300]
        raise UpstreamError(f"Alpaca API 錯誤(status={resp.status_code}):{text}")


def _bars_to_df(bars: list[dict]) -> pd.DataFrame:
    """Normalize Alpaca's {t,o,h,l,c,v} bar dicts to the common OHLCV shape."""
    df = pd.DataFrame(bars)
    df = df.rename(
        columns={"t": "Date", "o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"}
    )
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    return df[["Open", "High", "Low", "Close", "Volume"]]


def _paginated_bars(url: str, params: dict) -> dict[str, list[dict]]:
    """GET url/params, following next_page_token for up to _MAX_EXTRA_PAGES more pages."""
    all_bars: dict[str, list[dict]] = {}
    page_token: str | None = None
    pages_fetched = 0

    while True:
        req_params = dict(params)
        if page_token:
            req_params["page_token"] = page_token

        resp = requests.get(url, headers=_headers(), params=req_params, timeout=30)
        _raise_for_status(resp)
        payload = resp.json()

        for sym, bars in (payload.get("bars") or {}).items():
            all_bars.setdefault(sym, []).extend(bars or [])

        page_token = payload.get("next_page_token")
        pages_fetched += 1
        if not page_token or pages_fetched > _MAX_EXTRA_PAGES:
            break

    return all_bars


class AlpacaProvider(Provider):
    name = "alpaca"
    label = "Alpaca(需金鑰,美股+加密)"
    supported_markets = {"us", "crypto"}
    supported_intervals = set(_TIMEFRAME.keys())

    def is_ready(self) -> bool:
        settings = get_settings()
        return bool(settings.alpaca_api_key and settings.alpaca_secret_key)

    def fetch_all(
        self, market: str, symbols: list[str], period_days: int = 120, interval: str = "1d"
    ) -> dict[str, pd.DataFrame | None]:
        if not symbols:
            return {}

        timeframe = _TIMEFRAME.get(interval, "1Day")
        # Calendar-day buffer (x1.6) so weekends/holidays don't eat into the
        # requested number of trading days.
        start_iso = (
            datetime.now(timezone.utc) - timedelta(days=period_days * 1.6)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        if market == "crypto":
            # yfinance-style "BTC-USD" -> Alpaca's "BTC/USD" for the request;
            # a reverse map restores the original spelling on the way out so
            # callers stay watchlist-agnostic.
            to_alpaca = {sym: sym.replace("-", "/") for sym in symbols}
            params = {
                "symbols": ",".join(to_alpaca.values()),
                "timeframe": timeframe,
                "start": start_iso,
                "limit": 10000,
            }
            raw = _paginated_bars(_CRYPTO_URL, params)
            from_alpaca = {v: k for k, v in to_alpaca.items()}
            raw = {from_alpaca.get(sym, sym): bars for sym, bars in raw.items()}
        else:
            params = {
                "symbols": ",".join(symbols),
                "timeframe": timeframe,
                "start": start_iso,
                "limit": 10000,
                "adjustment": "split",
                "feed": get_settings().alpaca_feed,
            }
            raw = _paginated_bars(_STOCKS_URL, params)

        result: dict[str, pd.DataFrame | None] = {}
        for sym in symbols:
            bars = raw.get(sym)
            result[sym] = _bars_to_df(bars) if bars else None
        return result
