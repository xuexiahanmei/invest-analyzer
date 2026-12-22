"""Trade plan entities: one persisted AI trade plan, and what happened after it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class TradePlanRecord:
    id: int
    created_at: str
    symbol: str
    market: str
    interval: str
    strategy: str
    model: str
    data_source: str
    status: str  # running | succeeded | failed
    error: Optional[str] = None
    direction: Optional[str] = None
    plan_json: Optional[str] = None  # schemas.response.TradePlan as JSON
    last_close: Optional[float] = None
    as_of: Optional[str] = None
    cost_usd: Optional[float] = None


@dataclass
class PlanOutcome:
    """A plan replayed against the bars that came after it (one plan_outcomes row).

    status: pending (limit order not filled yet) | open | closed | expired
    (limit order never filled) | neutral (nothing to trade) | invalid (stop or
    targets on the wrong side of the entry).
    """

    status: str
    filled_at: Optional[str] = None
    fill_price: Optional[float] = None
    tp1_hit: bool = False  # the nearer target was reached (half the position exited)
    exit_at: Optional[str] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None  # stop | target | breakeven
    r_multiple: Optional[float] = None  # realized once closed, marked to the last close while open
    last_bar: Optional[str] = None  # the last bar replayed
    evaluated_at: Optional[str] = None
