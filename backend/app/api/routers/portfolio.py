"""Paper-portfolio endpoints: add or import positions, refresh quotes, snapshot,
close, delete.

Thin router: every rule (entry backfill, stop / target settlement, SPY
benchmark, summary math) lives in portfolio_service.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas.common import ApiResponse
from app.schemas.request import AddPositionRequest, ClosePositionRequest, ImportPositionsRequest
from app.schemas.response import PortfolioSnapshot, PositionOut
from app.services import portfolio_service

router = APIRouter()


@router.post("/portfolio/import")
def import_positions(req: ImportPositionsRequest) -> ApiResponse[dict]:
    result = portfolio_service.import_positions([p.model_dump() for p in req.positions])
    return ApiResponse.ok(result, message="匯入完成")


@router.post("/portfolio/refresh")
def refresh_portfolio() -> ApiResponse[PortfolioSnapshot]:
    data = portfolio_service.refresh()
    return ApiResponse.ok(PortfolioSnapshot(**data), message="行情已更新")


@router.get("/portfolio")
def get_portfolio() -> ApiResponse[PortfolioSnapshot]:
    return ApiResponse.ok(PortfolioSnapshot(**portfolio_service.snapshot()))


@router.post("/portfolio", status_code=201)
def add_position(req: AddPositionRequest) -> ApiResponse[PositionOut]:
    """Add one position; call /portfolio/refresh afterwards to price it."""
    position = portfolio_service.add_position(req.model_dump())
    return ApiResponse.ok(PositionOut(**position), message="已加入模擬倉")


@router.post("/portfolio/{position_id}/close")
def close_position(position_id: int, req: ClosePositionRequest) -> ApiResponse[PositionOut]:
    position = portfolio_service.close_position(position_id, req.exit_price, req.exit_date)
    return ApiResponse.ok(PositionOut(**position), message="已平倉")


@router.delete("/portfolio/{position_id}")
def delete_position(position_id: int) -> ApiResponse[dict]:
    portfolio_service.delete_position(position_id)  # raises NotFoundError -> 404
    return ApiResponse.ok({"deleted": position_id}, message="已刪除")
