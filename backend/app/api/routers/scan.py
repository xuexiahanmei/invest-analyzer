"""VCP scan endpoints: read the watch list and breakout record, start a new scan."""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas.common import ApiResponse
from app.schemas.response import VcpReport
from app.services.scan import scan_service

router = APIRouter()


@router.get("/scans/vcp")
def get_vcp_report() -> ApiResponse[VcpReport]:
    return ApiResponse.ok(scan_service.report())


@router.post("/scans/vcp", status_code=202)
def start_vcp_scan() -> ApiResponse[VcpReport]:
    """Start a scan in the background (a few minutes); poll GET /scans/vcp for the result."""
    return ApiResponse.ok(scan_service.start(), message="掃描已開始")
