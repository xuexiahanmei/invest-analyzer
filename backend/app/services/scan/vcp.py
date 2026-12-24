"""VCP (volatility contraction pattern) screen over a whole stock universe.

A VCP is a stock in a strong uptrend that pauses in a base whose pullbacks get
shallower while volume dries up; the breakout above the last contraction's high
(the pivot) on heavy volume is the entry. The rules are the "v2 baseline" of the
local study in docs/reference/J_Law_VCP (round 3), kept unchanged on purpose:

- Swings. A zigzag whose reversal threshold is 1.5x the stock's 20-day average
  daily range (clipped to 2-8%) splits the chart into swing highs and lows.
- Base. It starts at the highest swing high of the last 250 bars and holds 2-6
  contractions, each no deeper than the one before, the first at most 35% and
  the last at most 10%. It is at least 15 bars long, its pivot is at least 5 bars
  old and within 10% of the base's high, and the 10-day average volume is below
  the 50-day one.
- Stock. Close >= $10 with $10M average daily turnover, Minervini's trend
  template, and relative strength (RS) in the top 30% of the universe.
- Breakout. The close clears the pivot by at most 5% on at least 1.5x the
  previous 50-day average volume. The stop is the last contraction's low, but
  never more than 8% below the entry.

That study found no proven edge over holding the same strong stocks without the
pattern, so the output is a watch list for a person to judge, not buy signals.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import NamedTuple

import numpy as np
import pandas as pd

# Swings
LOOKBACK_BARS = 250
SWING_RANGE_MULTIPLE = 1.5
MIN_SWING, MAX_SWING = 0.02, 0.08
DEFAULT_SWING = 0.03  # while there are fewer than 20 bars to measure the daily range

# Base
MIN_CONTRACTIONS, MAX_CONTRACTIONS = 2, 6
MAX_FIRST_DEPTH, MAX_LAST_DEPTH = 0.35, 0.10
MIN_BASE_BARS, MIN_PIVOT_BARS = 15, 5
MIN_PIVOT_TO_BASE_HIGH = 0.90
MAX_VOLUME_DRYUP = 1.0  # 10-day over 50-day average volume

# Stock
MIN_PRICE, MIN_TURNOVER = 10.0, 10e6
MIN_RS = 70

# Breakout
MAX_EXTENSION = 1.05
MIN_BREAKOUT_VOLUME = 1.5
MAX_STOP_DISTANCE = 0.08


@dataclass(frozen=True)
class Bars:
    """Daily bars of many stocks, one (date x symbol) table per field."""

    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame

    def select(self, symbols: pd.Index) -> Bars:
        return Bars(self.high[symbols], self.low[symbols], self.close[symbols], self.volume[symbols])


class Swing(NamedTuple):
    bar: int
    is_high: bool
    confirmed_at: int  # the bar whose reversal proved this swing


@dataclass(frozen=True)
class Base:
    """A stock's base as of the close of one bar."""

    depths: tuple[float, ...]  # each contraction's fall from high to low, oldest first
    pivot: float  # high of the last contraction: the price to break out of
    last_low: float  # low of the last contraction
    high: float  # highest price of the base
    pivot_bars: int  # bars since the pivot high
    bars: int  # bars since the base's high

    def is_vcp(self) -> bool:
        return (
            MIN_CONTRACTIONS <= len(self.depths) <= MAX_CONTRACTIONS
            and all(later <= earlier for earlier, later in zip(self.depths, self.depths[1:]))
            and self.depths[0] <= MAX_FIRST_DEPTH
            and self.depths[-1] <= MAX_LAST_DEPTH
            and self.pivot_bars >= MIN_PIVOT_BARS
            and self.bars >= MIN_BASE_BARS
            and self.pivot >= MIN_PIVOT_TO_BASE_HIGH * self.high
        )

    def stop_for(self, entry: float) -> float:
        return max(self.last_low, entry * (1 - MAX_STOP_DISTANCE))


@dataclass(frozen=True)
class Candidate:
    """One stock with a valid base: broken out on `day`, or still waiting below its pivot."""

    symbol: str
    day: date
    close: float
    rs: float
    volume_ratio: float  # the day's volume over the previous 50-day average
    base: Base


@dataclass(frozen=True)
class ScreenResult:
    as_of: date
    universe_size: int  # stocks ranked for RS: liquid at least once in the window
    breakouts: list[Candidate]  # newest first
    setups: list[Candidate]  # closest to the pivot first


def screen(bars: Bars, breakout_days: int = 1) -> ScreenResult:
    """Breakouts of the last `breakout_days` bars, and bases still waiting at the last bar."""
    bars = bars.select(_ever_liquid(bars))
    last = len(bars.close) - 1
    first_day = max(last - breakout_days + 1, 1)

    strong = _strong_stocks(bars)
    rs = _relative_strength(bars.close)
    average_volume_10 = bars.volume.rolling(10).mean()
    average_volume_50 = bars.volume.rolling(50).mean()
    dries_up = (average_volume_10 / average_volume_50 < MAX_VOLUME_DRYUP).to_numpy()
    volume_ratio = (bars.volume / average_volume_50.shift(1)).to_numpy()
    qualifies = strong.to_numpy() & (rs.to_numpy() >= MIN_RS)
    close = bars.close.to_numpy()

    breakouts: list[Candidate] = []
    setups: list[Candidate] = []
    for column in np.flatnonzero(qualifies[first_day:].any(axis=0)):
        symbol = str(bars.close.columns[column])
        high, low = bars.high[symbol].to_numpy(), bars.low[symbol].to_numpy()
        swings = find_swings(high, low)

        def candidate(day: int, base: Base) -> Candidate:
            return Candidate(
                symbol=symbol, day=bars.close.index[day].date(), close=float(close[day, column]),
                rs=float(rs.iat[day, column]), volume_ratio=float(volume_ratio[day, column]), base=base,
            )

        for day in range(first_day, last + 1):
            # The base is judged at the close before the breakout.
            if not (qualifies[day, column] and dries_up[day - 1, column]):
                continue
            if volume_ratio[day, column] < MIN_BREAKOUT_VOLUME:
                continue
            base = find_base(high, low, swings, day - 1)
            if base and base.is_vcp() and base.pivot < close[day, column] <= MAX_EXTENSION * base.pivot:
                breakouts.append(candidate(day, base))

        if qualifies[last, column] and dries_up[last, column]:
            base = find_base(high, low, swings, last)
            if base and base.is_vcp() and close[last, column] <= base.pivot:
                setups.append(candidate(last, base))

    return ScreenResult(
        as_of=bars.close.index[last].date(),
        universe_size=bars.close.shape[1],
        breakouts=sorted(breakouts, key=lambda c: (c.day, c.rs), reverse=True),
        setups=sorted(setups, key=lambda c: c.base.pivot / c.close),
    )


# ---------------------------------------------------------------------------
# Stock filters
# ---------------------------------------------------------------------------

def _liquid(bars: Bars) -> pd.DataFrame:
    turnover = (bars.close * bars.volume).rolling(50).mean()
    return (bars.close >= MIN_PRICE) & (turnover >= MIN_TURNOVER)


def _ever_liquid(bars: Bars) -> pd.Index:
    """The universe RS is ranked in: stocks that met the liquidity rule at some point."""
    return bars.close.columns[_liquid(bars).any().to_numpy()]


def _strong_stocks(bars: Bars) -> pd.DataFrame:
    """Liquid now, and passing Minervini's trend template."""
    close = bars.close
    sma50, sma150, sma200 = (close.rolling(n).mean() for n in (50, 150, 200))
    return (
        _liquid(bars)
        & (close > sma50) & (close > sma150) & (close > sma200)
        & (sma50 > sma150) & (sma150 > sma200) & (sma200 > sma200.shift(21))
        & (close >= 1.30 * bars.low.rolling(252).min())
        & (close >= 0.75 * bars.high.rolling(252).max())
    )


def _relative_strength(close: pd.DataFrame) -> pd.DataFrame:
    """Percentile (0-100) of a past-year return weighted towards the last quarter."""
    score = (
        0.4 * close / close.shift(63) + 0.2 * close / close.shift(126)
        + 0.2 * close / close.shift(189) + 0.2 * close / close.shift(252)
    )
    return score.rank(axis=1, pct=True) * 100


# ---------------------------------------------------------------------------
# Swings and bases
# ---------------------------------------------------------------------------

def find_swings(high: np.ndarray, low: np.ndarray) -> list[Swing]:
    """Zigzag swing points, oldest first.

    A swing high is confirmed once a low falls one threshold below it, a swing
    low once a high rises one threshold above it, so the swings confirmed by any
    bar never depend on later ones.
    """
    daily_range = pd.Series(high / low - 1).rolling(20).mean()
    thresholds = (
        (SWING_RANGE_MULTIPLE * daily_range).clip(MIN_SWING, MAX_SWING).fillna(DEFAULT_SWING).tolist()
    )
    highs, lows = high.tolist(), low.tolist()
    valid = [i for i, h in enumerate(highs) if h == h]  # skip NaN bars (h != h)
    if not valid:
        return []

    swings: list[Swing] = []
    rising, extreme = True, valid[0]  # start by tracking a running high
    for bar in valid[1:]:
        if rising:
            if highs[bar] >= highs[extreme]:
                extreme = bar
            elif lows[bar] <= highs[extreme] * (1 - thresholds[bar]):
                swings.append(Swing(extreme, True, bar))
                rising, extreme = False, _lowest(low, extreme + 1, bar)
        elif lows[bar] <= lows[extreme]:
            extreme = bar
        elif highs[bar] >= lows[extreme] * (1 + thresholds[bar]):
            swings.append(Swing(extreme, False, bar))
            rising, extreme = True, _highest(high, extreme + 1, bar)
    return swings


def _lowest(low: np.ndarray, start: int, end: int) -> int:
    """Index of the lowest low in [start, end]; the latest one on a tie."""
    window = low[start:end + 1][::-1]
    return end - int(np.nanargmin(window))


def _highest(high: np.ndarray, start: int, end: int) -> int:
    """Index of the highest high in [start, end]; the latest one on a tie."""
    window = high[start:end + 1][::-1]
    return end - int(np.nanargmax(window))


def find_base(high: np.ndarray, low: np.ndarray, swings: list[Swing], as_of: int) -> Base | None:
    """The base a stock is in at the close of bar `as_of`, using nothing later.

    Returns None when there is no base, e.g. the stock is making new highs.
    """
    window_start = max(0, as_of - LOOKBACK_BARS + 1)
    known = [s for s in swings if s.confirmed_at <= as_of and s.bar >= window_start]
    if not known:
        return None

    # Pair every swing high with the low that follows it: one pair per contraction.
    tops: list[int] = []
    bottoms: list[int] = []
    for swing in known:
        if swing.is_high:
            tops.append(swing.bar)
        elif len(bottoms) < len(tops):
            bottoms.append(swing.bar)

    last = known[-1]
    if last.bar >= as_of:
        if last.is_high:
            return None
    elif last.is_high:  # still falling from the last high
        bottoms.append(last.bar + 1 + int(np.nanargmin(low[last.bar + 1:as_of + 1])))
    else:  # rising since the last low
        top = last.bar + 1 + int(np.nanargmax(high[last.bar + 1:as_of + 1]))
        # A high above the previous contraction's top starts a new, still
        # unconfirmed contraction: the tight area on the right side of a base.
        if not tops or high[top] > high[tops[-1]]:
            if top >= as_of:  # making that high right now: no pivot yet
                return None
            tops.append(top)
            bottoms.append(top + 1 + int(np.nanargmin(low[top + 1:as_of + 1])))
    if not tops or len(tops) != len(bottoms):
        return None

    start = max(range(len(tops)), key=lambda i: high[tops[i]])  # the base starts at its highest top
    if np.nanmax(high[window_start:as_of + 1]) > high[tops[start]] * 1.0001:
        return None  # the true high of the window is not a swing high
    tops, bottoms = tops[start:], bottoms[start:]
    return Base(
        depths=tuple(float(1 - low[b] / high[t]) for t, b in zip(tops, bottoms)),
        pivot=float(high[tops[-1]]),
        last_low=float(low[bottoms[-1]]),
        high=float(high[tops[0]]),
        pivot_bars=as_of - tops[-1],
        bars=as_of - tops[0],
    )
