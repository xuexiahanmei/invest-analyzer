"""TradePlan entity: one persisted AI trade plan for a single symbol."""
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
