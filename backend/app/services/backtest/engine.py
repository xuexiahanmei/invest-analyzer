"""Single-asset, long-only trade simulator.

Execution model (kept deliberately simple and conservative):
- target[t] is the position wanted after bar t's close; it is filled at bar
  t+1's open, so a signal can never trade on the price that produced it.
- Fully invested or fully in cash; no leverage, no shorting.
- Costs (commission + slippage) are a fraction of equity charged per side.
- Equity is marked to market at every close.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Trade:
    entry_date: pd.Timestamp
    entry_price: float
    exit_date: pd.Timestamp
    exit_price: float
    return_pct: float  # after costs
    days_held: int  # calendar days
    is_open: bool  # still held at the end; marked at the last close, exit cost not charged


@dataclass
class SimulationResult:
    equity: pd.Series  # 1.0 at the first bar
    in_market: pd.Series  # True while holding during a bar
    trades: list[Trade]


def simulate(bars: pd.DataFrame, target: pd.Series, cost: float) -> SimulationResult:
    opens = bars["Open"].to_numpy(dtype=float)
    closes = bars["Close"].to_numpy(dtype=float)
    dates = bars.index
    wanted = target.reindex(bars.index, fill_value=False).to_numpy(dtype=bool)

    equity = 1.0
    equity_curve = [equity]
    in_market = [False]
    trades: list[Trade] = []
    holding = False
    entry_index = 0

    def record_trade(exit_index: int, exit_price: float, is_open: bool) -> None:
        sides = 1 if is_open else 2
        entry_price = opens[entry_index]
        ret = exit_price / entry_price * (1 - cost) ** sides - 1
        trades.append(
            Trade(
                entry_date=dates[entry_index],
                entry_price=entry_price,
                exit_date=dates[exit_index],
                exit_price=exit_price,
                return_pct=ret * 100,
                days_held=(dates[exit_index] - dates[entry_index]).days,
                is_open=is_open,
            )
        )

    for i in range(1, len(bars)):
        want = wanted[i - 1]
        if want and not holding:  # buy at today's open, hold to the close
            holding = True
            entry_index = i
            equity *= (1 - cost) * closes[i] / opens[i]
        elif holding and not want:  # sell at today's open
            holding = False
            equity *= opens[i] / closes[i - 1] * (1 - cost)
            record_trade(i, opens[i], is_open=False)
        elif holding:
            equity *= closes[i] / closes[i - 1]
        equity_curve.append(equity)
        in_market.append(holding)

    if holding:
        record_trade(len(bars) - 1, closes[-1], is_open=True)

    return SimulationResult(
        equity=pd.Series(equity_curve, index=dates),
        in_market=pd.Series(in_market, index=dates),
        trades=trades,
    )


def buy_and_hold(bars: pd.DataFrame, cost: float) -> pd.Series:
    """Benchmark equity: buy at the first close (one side of cost), hold to the end."""
    closes = bars["Close"]
    return closes / closes.iloc[0] * (1 - cost)
