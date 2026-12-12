"""FinMind provider: Taiwan daily bars from TWSE / TPEx data, adjusted locally.

FinMind's free tier only has raw prices (its adjusted-price dataset is paid),
so prices are adjusted here the same way brokers build 還原股價: on every
corporate action, all earlier prices are multiplied by
(reference price after the event / price before it). Events used:
- ex-dividend / ex-rights (TaiwanStockDividendResult)
- capital reductions (TaiwanStockCapitalReductionReferencePrice)
- splits and par-value changes (TaiwanStockSplitPrice / TaiwanStockParValueChange)
Splits, par-value changes and capital reductions also change the share
count, so earlier volume is rescaled to today's share units.

FinMind's dividend history starts mid-2003, so bars before ADJUSTED_SINCE
can't be adjusted correctly and are not returned.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

import pandas as pd

from app.services.providers import finmind_api
from app.services.providers.base import Provider

ADJUSTED_SINCE = date(2003, 7, 1)
_PRICE_COLUMNS = ["Open", "High", "Low", "Close"]


@dataclass(frozen=True)
class AdjustmentEvent:
    date: pd.Timestamp
    factor: float  # multiply every earlier price by this
    changes_share_count: bool  # also rescale earlier volume by 1 / factor


def _events_from(frame: pd.DataFrame, before: str, after: str, changes_share_count: bool) -> list[AdjustmentEvent]:
    """Build events from a FinMind table with a date column and before / after prices."""
    events = []
    for row in frame.to_dict("records"):
        before_price, after_price = row.get(before), row.get(after)
        if before_price and after_price and before_price > 0 and after_price > 0:
            events.append(
                AdjustmentEvent(pd.Timestamp(row["date"]), after_price / before_price, changes_share_count)
            )
    return events


def _rows_for(frame: pd.DataFrame, stock_id: str) -> pd.DataFrame:
    return frame[frame["stock_id"] == stock_id] if not frame.empty else frame


@lru_cache(maxsize=8)
def _market_wide(dataset: str, start: date) -> pd.DataFrame:
    """Whole-market tables (splits, par-value changes), cached per start date.

    The backtest CLI fetches one symbol per call; caching keeps it at one
    request per table. Keys change as `start` moves with the calendar, so
    a long-running server doesn't keep stale tables forever. Callers must
    not mutate the returned frame.
    """
    return finmind_api.fetch(dataset, start)


def adjust_prices(bars: pd.DataFrame, events: list[AdjustmentEvent]) -> pd.DataFrame:
    """Back-adjust raw bars so corporate actions don't show up as price jumps."""
    price_factor = pd.Series(1.0, index=bars.index)
    volume_factor = pd.Series(1.0, index=bars.index)
    for event in events:
        earlier = bars.index < event.date
        price_factor.loc[earlier] *= event.factor
        if event.changes_share_count:
            volume_factor.loc[earlier] /= event.factor

    adjusted = bars.copy()
    for col in _PRICE_COLUMNS:
        adjusted[col] = bars[col] * price_factor
    adjusted["Volume"] = bars["Volume"] * volume_factor
    return adjusted


def _raw_bars(stock_id: str, start: date) -> pd.DataFrame | None:
    raw = finmind_api.fetch("TaiwanStockPrice", start, stock_id)
    if raw.empty:
        return None
    bars = pd.DataFrame(
        {
            "Open": raw["open"],
            "High": raw["max"],
            "Low": raw["min"],
            "Close": raw["close"],
            "Volume": raw["Trading_Volume"],
        }
    )
    bars.index = pd.DatetimeIndex(pd.to_datetime(raw["date"]), name="Date")
    bars = bars[bars["Close"] > 0]  # suspended days come back as all-zero rows
    return bars.sort_index() if not bars.empty else None


class FinMindProvider(Provider):
    name = "finmind"
    label = "FinMind(台股,免金鑰;設 token 提高額度)"
    supported_markets = {"tw"}
    supported_intervals = {"1d"}

    def is_ready(self) -> bool:
        # A token only raises the hourly quota; the API works without one.
        return True

    def fetch_all(
        self, market: str, symbols: list[str], period_days: int = 120, interval: str = "1d"
    ) -> dict[str, pd.DataFrame | None]:
        """Adjusted daily OHLCV per symbol: 3 requests per symbol + 2 market-wide (cached)."""
        if not symbols:
            return {}
        start = max(date.today() - timedelta(days=period_days), ADJUSTED_SINCE)
        # Splits and par-value changes can be fetched for the whole market at once.
        splits = _market_wide("TaiwanStockSplitPrice", start)
        par_changes = _market_wide("TaiwanStockParValueChange", start)

        result: dict[str, pd.DataFrame | None] = {}
        for symbol in symbols:
            stock_id = finmind_api.to_stock_id(symbol)
            bars = _raw_bars(stock_id, start)
            if bars is None:
                result[symbol] = None
                continue
            dividends = finmind_api.fetch("TaiwanStockDividendResult", start, stock_id)
            reductions = finmind_api.fetch("TaiwanStockCapitalReductionReferencePrice", start, stock_id)
            events = (
                _events_from(dividends, "before_price", "after_price", changes_share_count=False)
                + _events_from(
                    reductions, "ClosingPriceonTheLastTradingDay", "PostReductionReferencePrice",
                    changes_share_count=True,
                )
                + _events_from(_rows_for(splits, stock_id), "before_price", "after_price", changes_share_count=True)
                + _events_from(
                    _rows_for(par_changes, stock_id), "before_close", "after_ref_close", changes_share_count=True
                )
            )
            result[symbol] = adjust_prices(bars, events)
        return result
