"""Analysis entity: one persisted analysis run."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Analysis:
    id: int
    created_at: str
    market: str
    symbols: str
    strategy: str
    model: str
    result: str
    cost_usd: Optional[float]
    trigger: str
    status: str
    error: Optional[str] = None
    data_source: str = "yfinance"
