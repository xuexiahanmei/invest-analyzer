"""Rule-based backtest strategies.

A strategy turns daily bars into a target position series: True means "hold
the asset after this bar's close". The engine fills that target at the NEXT
bar's open, so a strategy may use the current bar's close freely without
look-ahead.

Unlike the prompts in prompts/*.md (which the AI interprets), these rules are
fully mechanical, so the same history always gives the same trades. Adding a
strategy means writing one signal function and registering it in STRATEGIES.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd

from app.exceptions import BadRequestError

SignalFn = Callable[[pd.DataFrame], pd.Series]


@dataclass(frozen=True)
class Strategy:
    name: str
    label: str
    description: str
    warmup_bars: int  # bars of history needed before the first valid signal
    signal: SignalFn
    # Columns beyond Open/Close the signal reads, e.g. ("Volume",) or chip
    # columns from tw_chips; the warm-up counts from the first bar that has them.
    required_columns: tuple[str, ...] = ()


def _positions(entries: pd.Series, exits: pd.Series) -> pd.Series:
    """Turn entry / exit conditions into a holding series.

    Flat -> holding on an entry bar; holding -> flat on an exit bar. An exit
    and a re-entry never happen on the same bar.
    """
    holding = False
    target = []
    for is_entry, is_exit in zip(entries, exits):
        if holding and is_exit:
            holding = False
        elif not holding and is_entry:
            holding = True
        target.append(holding)
    return pd.Series(target, index=entries.index)


def _month_end_mask(index: pd.DatetimeIndex) -> pd.Series:
    """True on the last bar of each calendar month."""
    month_id = pd.Series(index.year * 12 + index.month, index=index)
    return month_id != month_id.shift(-1)


# --- trend_200ma -------------------------------------------------------------
# Mechanical version of prompts/trend_200ma.md (Faber-style 200-day regime).
# The slope definition matches indicators._sma200 so the backtest and the AI
# brief agree on what "rising / flat / falling" means.
SMA_LENGTH = 200
SLOPE_LOOKBACK = 20  # compare SMA200 with its value 20 bars earlier
FLAT_BAND = 0.001  # within ±0.1% counts as flat
BORDER_BAND = 0.01  # close within ±1% of SMA200 is the "wait" zone


def _trend_200ma(bars: pd.DataFrame) -> pd.Series:
    """Buy at a month-end close in a bull regime; sell on any daily close in a bear regime.

    - Bull regime (entry): close > SMA200 by more than 1%, and SMA200 is
      rising or flat. Checked only on the last bar of each month, because the
      prompt calls this a monthly strategy and says to wait in the border zone.
    - Bear regime (exit): close < SMA200, or SMA200 falling with the close
      within 1% above it. Checked every day ("close below SMA200 = exit").
    """
    close = bars["Close"]
    sma = close.rolling(SMA_LENGTH).mean()
    sma_before = sma.shift(SLOPE_LOOKBACK)

    # Comparisons against NaN are False, so bars without enough history
    # never count as bull (no entry) or bear (nothing to exit anyway).
    rising_or_flat = sma >= sma_before * (1 - FLAT_BAND)
    falling = sma < sma_before * (1 - FLAT_BAND)
    bull = (close > sma * (1 + BORDER_BAND)) & rising_or_flat
    bear = (close < sma) | (falling & (close <= sma * (1 + BORDER_BAND)))
    return _positions(entries=bull & _month_end_mask(close.index), exits=bear)


# --- breakout / volume_breakout ----------------------------------------------
# A matched pair: identical price rules, the second one also demands heavy
# volume on the breakout day, so comparing them isolates what volume adds.
# Price rules: Turtle Trading System 2 (55-day breakout in, 20-day low out),
# using closes instead of intraday highs/lows to fit the next-open fill model.
# Volume rule: O'Neil / Minervini, same threshold as the VCP study in
# docs/reference/J_Law_VCP (breakout volume >= 1.5x the prior 50-day average).
BREAKOUT_LOOKBACK = 55
EXIT_LOOKBACK = 20
VOLUME_AVG_LENGTH = 50
VOLUME_MULTIPLE = 1.5


def _breakout_rules(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(new 55-day closing high, new 20-day closing low), each vs the bars before today."""
    prior_high = close.rolling(BREAKOUT_LOOKBACK).max().shift(1)
    prior_low = close.rolling(EXIT_LOOKBACK).min().shift(1)
    return close > prior_high, close < prior_low


def _breakout(bars: pd.DataFrame) -> pd.Series:
    new_high, new_low = _breakout_rules(bars["Close"])
    return _positions(entries=new_high, exits=new_low)


def _volume_breakout(bars: pd.DataFrame) -> pd.Series:
    new_high, new_low = _breakout_rules(bars["Close"])
    volume = bars["Volume"]
    prior_avg_volume = volume.rolling(VOLUME_AVG_LENGTH).mean().shift(1)
    heavy_volume = volume >= prior_avg_volume * VOLUME_MULTIPLE
    return _positions(entries=new_high & heavy_volume, exits=new_low)


# --- foreign_buying / trust_buying -------------------------------------------
# "Follow the institutions", a common Taiwan-market heuristic: hold while an
# investor group keeps net buying, leave once it keeps net selling. Five days
# is one trading week -- a round number, not a tuned one.
STREAK_DAYS = 5


def _streak(condition: pd.Series, days: int) -> pd.Series:
    """True when `condition` held on each of the last `days` bars."""
    return condition.astype(float).rolling(days).sum() == days


def _follow_net_buying(column: str) -> SignalFn:
    def signal(bars: pd.DataFrame) -> pd.Series:
        net = bars[column]  # NaN before the data starts compares as False
        return _positions(
            entries=_streak(net > 0, STREAK_DAYS),
            exits=_streak(net < 0, STREAK_DAYS),
        )

    return signal


STRATEGIES: dict[str, Strategy] = {
    s.name: s
    for s in (
        Strategy(
            name="trend_200ma",
            label="200 日均線趨勢跟蹤",
            description="月底收盤站上 SMA200 逾 1% 且均線不下彎才買;任一天收盤跌破 SMA200 就賣",
            warmup_bars=SMA_LENGTH + SLOPE_LOOKBACK,
            signal=_trend_200ma,
        ),
        Strategy(
            name="breakout",
            label="55 日突破(不看量,對照組)",
            description="收盤創 55 日新高就買;收盤跌破 20 日新低就賣",
            warmup_bars=BREAKOUT_LOOKBACK + 1,
            signal=_breakout,
        ),
        Strategy(
            name="volume_breakout",
            label="55 日放量突破",
            description="收盤創 55 日新高、且當天成交量 ≥ 前 50 日均量 1.5 倍才買;收盤跌破 20 日新低就賣",
            warmup_bars=max(BREAKOUT_LOOKBACK, VOLUME_AVG_LENGTH) + 1,
            signal=_volume_breakout,
            required_columns=("Volume",),
        ),
        Strategy(
            name="foreign_buying",
            label="外資連買(台股)",
            description=f"外資連續 {STREAK_DAYS} 天買超就買;連續 {STREAK_DAYS} 天賣超就賣",
            warmup_bars=STREAK_DAYS,
            signal=_follow_net_buying("ForeignNet"),
            required_columns=("ForeignNet",),
        ),
        Strategy(
            name="trust_buying",
            label="投信連買(台股)",
            description=f"投信連續 {STREAK_DAYS} 天買超就買;連續 {STREAK_DAYS} 天賣超就賣",
            warmup_bars=STREAK_DAYS,
            signal=_follow_net_buying("TrustNet"),
            required_columns=("TrustNet",),
        ),
    )
}


def get_strategy(name: str) -> Strategy:
    strategy = STRATEGIES.get(name)
    if strategy is None:
        raise BadRequestError(f"未知的回測策略:{name}。可用策略:{', '.join(STRATEGIES)}")
    return strategy
