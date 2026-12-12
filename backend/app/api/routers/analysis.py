"""Analysis endpoints: run an analysis and browse history."""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.exceptions import NotFoundError
from app.repositories import analysis_repository
from app.schemas.common import ApiResponse
from app.schemas.request import AnalyzeRequest
from app.schemas.response import AnalysisListItem, AnalysisResponse
from app.services import analysis_service

router = APIRouter()


@router.post("/analyze", status_code=202)
def analyze(req: AnalyzeRequest) -> ApiResponse[AnalysisResponse]:
    """Start one analysis in the background; poll GET /analyses/{id} for the result."""
    result = analysis_service.start_analysis(
        market=req.market,
        strategy=req.strategy,
        model=req.model,
        symbols=req.symbols,
        lookback_days=req.lookback_days,
        interval=req.interval,
        trigger="manual",
        data_source=req.data_source,
        indicators=req.indicators,
    )
    return ApiResponse.ok(result, message="分析已開始")


@router.get("/analyses")
def list_analyses(limit: int = Query(50, ge=1, le=200)) -> ApiResponse[list[AnalysisListItem]]:
    rows = analysis_repository.list_recent(limit)
    items = [AnalysisListItem(**row) for row in rows]
    return ApiResponse.ok(items)


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: int) -> ApiResponse[AnalysisResponse]:
    row = analysis_repository.get(analysis_id)
    if not row:
        raise NotFoundError("找不到該分析紀錄")
    resp = AnalysisResponse(
        id=row.id,
        market=row.market,
        strategy=row.strategy,
        symbols=[s.strip() for s in row.symbols.split(",") if s.strip()],
        model=row.model,
        cost_usd=row.cost_usd,
        trigger=row.trigger,
        result=row.result,
        status=row.status,
        error=row.error,
        data_source=row.data_source,
    )
    return ApiResponse.ok(resp)
