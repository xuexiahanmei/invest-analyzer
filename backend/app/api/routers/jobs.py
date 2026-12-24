"""Schedule endpoints: set up jobs, run one now, and read the run log."""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas.common import ApiResponse
from app.schemas.schedule import JobIn, JobOut, JobRunOut
from app.services.schedule import schedule_service

router = APIRouter()


@router.get("/jobs")
def list_jobs() -> ApiResponse[list[JobOut]]:
    return ApiResponse.ok(schedule_service.list_jobs())


@router.post("/jobs", status_code=201)
def create_job(req: JobIn) -> ApiResponse[JobOut]:
    return ApiResponse.ok(schedule_service.create_job(req), message="排程已新增")


@router.get("/jobs/runs")
def list_runs(limit: int = Query(30, ge=1, le=200)) -> ApiResponse[list[JobRunOut]]:
    return ApiResponse.ok(schedule_service.list_runs(limit))


@router.put("/jobs/{job_id}")
def update_job(job_id: int, req: JobIn) -> ApiResponse[JobOut]:
    """Replace a job's settings; its next run is worked out again from now."""
    return ApiResponse.ok(schedule_service.update_job(job_id, req), message="排程已更新")


@router.delete("/jobs/{job_id}")
def delete_job(job_id: int) -> ApiResponse[dict]:
    schedule_service.delete_job(job_id)
    return ApiResponse.ok({"deleted": job_id}, message="排程已刪除")


@router.post("/jobs/{job_id}/run", status_code=202)
def run_job(job_id: int) -> ApiResponse[JobRunOut]:
    """Start a job in the background; its outcome shows up in GET /jobs and /jobs/runs."""
    return ApiResponse.ok(schedule_service.run_now(job_id), message="已開始執行")
