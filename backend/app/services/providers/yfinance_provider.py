"""yfinance provider: free, no API key required, covers us/crypto/tw.

Fetches OHLCV for a market's whole watchlist in a single batched yfinance
call, then splits the result per symbol -- much faster than one request per
symbol once the watchlist has more than a couple of tickers.
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

from app.services.providers.base import Provider


def _has_close_data(df: pd.DataFrame | None) -> bool:
    """A per-symbol slice is usable only if it exists and has a real Close."""
    return (
        df is not None
        and not df.empty
        and "Close" in df.columns
        and not df["Close"].dropna().empty
    )


class YFinanceProvider(Provider):
    name = "yfinance"
    label = "Yahoo Finance(免費,免金鑰)"
    supported_markets = {"us", "crypto", "tw"}
    supported_intervals = {
        "1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "4h", "1d", "5d", "1wk", "1mo",
    }

    def is_ready(self) -> bool:
        # No API key required -- always usable.
        return True

    def fetch_all(
        self, market: str, symbols: list[str], period_days: int = 120, interval: str = "1d"
    ) -> dict[str, pd.DataFrame | None]:
        """Fetch OHLCV for every symbol in one batched yfinance call, then split per symbol.

        `market` is accepted for interface parity with other providers but is
        unused here: yfinance tickers are already self-describing strings
        (e.g. "AAPL", "BTC-USD", "2330.TW").

        yfinance's return shape depends on how many tickers were requested:
        multiple tickers come back with MultiIndex columns (level 0 =
        ticker), while a single ticker may come back with flat columns. Both
        shapes are normalized here so callers always get a plain per-symbol
        DataFrame.

        A symbol that's missing from the response, empty, or has an all-NaN
        Close column maps to None instead of failing the whole batch -- e.g.
        a mistyped ticker shouldn't prevent the rest of the watchlist from
        being analyzed.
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
