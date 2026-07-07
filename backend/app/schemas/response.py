"""Response DTOs."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class AnalysisResponse(BaseModel):
    id: int
    market: str
    strategy: str
    symbols: list[str]
    model: str
    cost_usd: Optional[float] = None
    trigger: str
    result: str


class AnalysisListItem(BaseModel):
    id: int
    created_at: str
    market: str
    symbols: str
    strategy: str
    model: str
    cost_usd: Optional[float] = None
    trigger: str


class JobInfo(BaseModel):
    id: str
    next_run: Optional[str] = None
    trigger: str


class StrategyList(BaseModel):
    strategies: list[str]


class RootInfo(BaseModel):
    app: str
    version: str
    default_model: str
    allowed_models: list[str]
    strategies: list[str]
    markets: list[str]
