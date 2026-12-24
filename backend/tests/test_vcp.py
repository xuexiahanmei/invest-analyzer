"""VCP rule tests on hand-drawn price paths: offline, no real market data.

The main path is a textbook pattern (a year of uptrend, then pullbacks of 19%,
9% and 4% while volume dries up), placed in a universe of flat stocks so its
relative strength is clearly the highest.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from app.services.scan import vcp

# (price reached, bars taken to get there)
_UPTREND_AND_BASE = [(50, 1), (100, 260), (82, 10), (98, 12), (90, 6), (97, 8), (94.5, 3), (96, 4)]
_PIVOT = 97 * 1.005  # the last contraction's high; _bars() draws highs 0.5% above the close


def _closes(legs: list[tuple[float, int]]) -> list[float]:
    """A path of straight lines through the given prices."""
    closes = [float(legs[0][0])]
    for price, bars in legs[1:]:
        closes += list(np.linspace(closes[-1], price, bars + 1)[1:])
    return closes


def _bars(last_days: list[tuple[float, float]] = ()) -> vcp.Bars:
    """The pattern plus `last_days` of (close, volume in millions), among nine flat stocks."""
    closes = _closes(_UPTREND_AND_BASE)
    volumes = [1.0] * (len(closes) - 10) + [0.6] * 10  # drying up at the end of the base
    closes += [close for close, _ in last_days]
    volumes += [volume for _, volume in last_days]
    days = pd.bdate_range(end="2026-06-30", periods=len(closes))
    close = pd.DataFrame({f"FLAT{i}": 50.0 for i in range(9)}, index=days).assign(VCP=closes)
    volume = pd.DataFrame(1e6, index=days, columns=close.columns).assign(VCP=np.array(volumes) * 1e6)
    return vcp.Bars(high=close * 1.005, low=close * 0.995, close=close, volume=volume)


# ---------------------------------------------------------------------------
# screen
# ---------------------------------------------------------------------------

def test_stock_below_its_pivot_is_a_setup():
    result = vcp.screen(_bars())
    assert result.breakouts == []
    [setup] = result.setups
    assert (setup.symbol, setup.close, setup.rs) == ("VCP", 96.0, 100.0)
    assert setup.base.pivot == pytest.approx(_PIVOT)
    assert [round(depth, 3) for depth in setup.base.depths] == [0.188, 0.091, 0.035]
    assert setup.base.bars == 43  # bars since the base's high
    assert result.universe_size == 10


def test_close_above_the_pivot_on_heavy_volume_is_a_breakout():
    result = vcp.screen(_bars([(99, 2.5)]))
    assert result.setups == []
    [breakout] = result.breakouts
    assert (breakout.symbol, breakout.close, breakout.day) == ("VCP", 99.0, result.as_of)
    assert breakout.volume_ratio > 2.5
    assert breakout.base.pivot == pytest.approx(_PIVOT)


@pytest.mark.parametrize(
    "close, volume",
    [
        (99, 1.0),  # not enough volume
        (103, 2.5),  # more than 5% above the pivot: too late to buy
        (97.2, 2.5),  # the high clears the pivot but the close does not
    ],
)
def test_weak_or_late_breakouts_are_ignored(close, volume):
    assert vcp.screen(_bars([(close, volume)])).breakouts == []


def test_breakouts_of_the_previous_days_are_found_too():
    bars = _bars([(99, 2.5), (100, 1.0), (101, 1.0)])
    assert vcp.screen(bars, breakout_days=1).breakouts == []
    [breakout] = vcp.screen(bars, breakout_days=3).breakouts
    assert breakout.close == 99.0


def test_weak_stock_is_not_a_setup():
    """The same base, but the flat stocks now did better over the past year."""
    bars = _bars()
    stronger = np.linspace(10, 50, len(bars.close))
    close = bars.close.assign(**{f"FLAT{i}": stronger for i in range(9)})
    result = vcp.screen(replace(bars, close=close, high=close * 1.005, low=close * 0.995))
    assert "VCP" not in [setup.symbol for setup in result.setups]


# ---------------------------------------------------------------------------
# Base rules
# ---------------------------------------------------------------------------

_GOOD_BASE = vcp.Base(
    depths=(0.20, 0.10, 0.05), pivot=97.0, last_low=92.0, high=100.0, pivot_bars=6, bars=40
)


@pytest.mark.parametrize(
    "changes, is_vcp",
    [
        ({}, True),
        ({"depths": (0.05,)}, False),  # a single pullback doesn't contract
        ({"depths": (0.20, 0.06, 0.08)}, False),  # a pullback deeper than the one before
        ({"depths": (0.36, 0.10)}, False),  # first pullback too deep
        ({"depths": (0.20, 0.11)}, False),  # last pullback not tight enough
        ({"pivot_bars": 4}, False),
        ({"bars": 14}, False),
        ({"pivot": 89.9}, False),  # pivot too far below the base's high
    ],
)
def test_is_vcp_checks_every_rule(changes, is_vcp):
    assert replace(_GOOD_BASE, **changes).is_vcp() is is_vcp


def test_stop_is_the_last_low_but_at_most_8_percent_away():
    assert _GOOD_BASE.stop_for(98.0) == 92.0
    assert replace(_GOOD_BASE, last_low=80.0).stop_for(100.0) == pytest.approx(92.0)


# ---------------------------------------------------------------------------
# No look-ahead
# ---------------------------------------------------------------------------

def test_swings_and_bases_never_use_later_bars():
    """Judging bar N must give the same answer whether or not later bars exist."""
    rng = np.random.default_rng(7)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.02, 400)))
    high = close * (1 + rng.uniform(0, 0.02, 400))
    low = close * (1 - rng.uniform(0, 0.02, 400))
    swings = vcp.find_swings(high, low)
    assert len(swings) > 10

    bases = 0
    for end in range(50, 400, 7):
        known_then = vcp.find_swings(high[: end + 1], low[: end + 1])
        assert known_then == [swing for swing in swings if swing.confirmed_at <= end]
        base = vcp.find_base(high, low, swings, end)
        assert base == vcp.find_base(high[: end + 1], low[: end + 1], known_then, end)
        bases += base is not None
    assert bases > 5  # the comparison above was not all None == None
