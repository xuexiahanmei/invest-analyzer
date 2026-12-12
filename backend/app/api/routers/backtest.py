"""Backtest endpoints: list rule-based strategies, run a backtest for one symbol.

Thin router: loading, simulation and chart shaping live in backtest_service.
The run is synchronous -- it takes seconds (data download + simulation), not
the minutes an AI analysis needs.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas.common import ApiResponse
from app.schemas.request import BacktestRequest
from app.schemas.response import BacktestResponse, BacktestStrategyInfo
from app.services import backtest_service

router = APIRouter()


@router.get("/backtest/strategies")
def list_backtest_strategies() -> ApiResponse[list[BacktestStrategyInfo]]:
    return ApiResponse.ok([BacktestStrategyInfo(**s) for s in backtest_service.list_strategies()])


@router.post("/backtest")
def run_backtest(req: BacktestRequest) -> ApiResponse[BacktestResponse]:
    data = backtest_service.run(
        symbol=req.symbol,
        strategy_names=req.strategies,
        start=req.start,
        end=req.end,
        cost=req.cost,
        data_source=req.data_source,
    )
    return ApiResponse.ok(BacktestResponse(**data), message="回測完成")
