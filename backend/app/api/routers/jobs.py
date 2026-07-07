"""Scheduler endpoints: list jobs and reload schedule.yaml."""
from __future__ import annotations

from fastapi import APIRouter

from app.core import scheduler as sched
from app.schemas.common import ApiResponse
from app.schemas.response import JobInfo

router = APIRouter()


@router.get("/jobs")
def list_jobs() -> ApiResponse[list[JobInfo]]:
    jobs = [JobInfo(**j) for j in sched.jobs_info()]
    return ApiResponse.ok(jobs)


@router.post("/jobs/reload")
def reload_jobs() -> ApiResponse[list[str]]:
    """Reload config/schedule.yaml without restarting the server."""
    return ApiResponse.ok(sched.reload(), message="排程已重新載入")
