"""Trade plan endpoints: start an AI trade plan for one symbol, browse past
plans, and score how they played out (the scorecard)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from app.schemas.common import ApiResponse
from app.schemas.request import TradePlanRequest
from app.schemas.response import PlanScorecard, TradePlanListItem, TradePlanResponse
from app.services import plan_outcome_service, trade_plan_service

router = APIRouter()


@router.post("/trade-plans", status_code=202)
def create_trade_plan(req: TradePlanRequest) -> ApiResponse[TradePlanResponse]:
    """Start one plan in the background; poll GET /trade-plans/{id} for the result."""
    plan_request = trade_plan_service.validate(
        symbol=req.symbol,
        interval=req.interval,
        strategy=req.strategy,
        model=req.model,
        data_source=req.data_source,
        market=req.market,
    )
    return ApiResponse.ok(trade_plan_service.start(plan_request), message="交易計畫分析已開始")


@router.get("/trade-plans")
def list_trade_plans(
    symbol: Optional[str] = Query(None, max_length=20),
    limit: int = Query(30, ge=1, le=200),
) -> ApiResponse[list[TradePlanListItem]]:
    return ApiResponse.ok(trade_plan_service.list_recent(symbol, limit))


# Declared before /trade-plans/{plan_id} so "scorecard" is never read as an id.
@router.get("/trade-plans/scorecard")
def get_scorecard() -> ApiResponse[PlanScorecard]:
    return ApiResponse.ok(PlanScorecard(**plan_outcome_service.scorecard()))


@router.post("/trade-plans/scorecard/refresh")
def refresh_scorecard() -> ApiResponse[PlanScorecard]:
    """Replay the bars after every unsettled plan, then return the updated scorecard."""
    return ApiResponse.ok(PlanScorecard(**plan_outcome_service.refresh()), message="計畫成績已更新")


@router.get("/trade-plans/{plan_id}")
def get_trade_plan(plan_id: int) -> ApiResponse[TradePlanResponse]:
    return ApiResponse.ok(trade_plan_service.get(plan_id))
