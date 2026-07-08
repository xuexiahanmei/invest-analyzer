"""Provider interface: pluggable market-data backends (yfinance / Alpaca / FMP).

Each provider fetches OHLCV bars for a batch of symbols and normalizes the
result to a common shape (Open/High/Low/Close/Volume columns, ascending time
order) so market_service never needs to know which backend produced the
data. A symbol that fails to fetch maps to None in the returned dict instead
of raising, so one bad ticker never fails the whole watchlist.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Provider(ABC):
    """Base class for a market-data backend.

    Subclasses set the class attributes below and implement is_ready() /
    fetch_all(). Attributes are plain class-level values (no enforcement
    machinery) to match this project's lightweight style.
    """

    name: str
    label: str
    supported_markets: set[str]
    supported_intervals: set[str]

    @abstractmethod
    def is_ready(self) -> bool:
        """Whether this provider can be used right now (e.g. an API key is set)."""
        raise NotImplementedError

    @abstractmethod
    def fetch_all(
        self, market: str, symbols: list[str], period_days: int, interval: str
    ) -> dict[str, pd.DataFrame | None]:
        """Fetch OHLCV for every symbol; a symbol that can't be fetched maps to None.

        The returned DataFrame (when not None) always has Open/High/Low/Close/
        Volume columns and is sorted by time ascending.
        """
        raise NotImplementedError
