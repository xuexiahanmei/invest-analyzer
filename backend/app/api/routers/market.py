"""Market data endpoints: chart bars for one symbol (no AI involved, returns in seconds)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from app.schemas.common import ApiResponse
from app.schemas.request import Timeframe
from app.schemas.response import ChartResponse
from app.services import chart_service

router = APIRouter()


@router.get("/market/bars")
def market_bars(
    symbol: str = Query(..., min_length=1, max_length=20),
    interval: Timeframe = Query("1d"),
    market: Optional[str] = Query(None, description="us | crypto | tw; guessed from the symbol when omitted"),
    data_source: Optional[str] = Query(None),
) -> ApiResponse[ChartResponse]:
    data = chart_service.chart(symbol, interval, market=market, data_source=data_source)
    return ApiResponse.ok(ChartResponse(**data))
