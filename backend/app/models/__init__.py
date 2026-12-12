"""Domain entities (DB row models)."""

from app.models.analysis import Analysis
from app.models.trade_plan import TradePlanRecord

__all__ = ["Analysis", "TradePlanRecord"]
