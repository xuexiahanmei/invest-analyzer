"""Schedule entities: a job the user set up, and one run of it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class JobRecord:
    id: int
    name: str
    enabled: bool
    catch_up: bool
    schedule_json: str  # schemas.schedule.Schedule as JSON
    task_json: str  # schemas.schedule.Task as JSON
    next_run_at: Optional[str]  # UTC ISO; None while disabled
    created_at: str
    updated_at: str


@dataclass
class JobRunRecord:
    id: int
    job_id: int
    job_name: str
    trigger: str  # schedule | catch_up | manual
    status: str  # queued | running | succeeded | failed | skipped
    message: Optional[str]
    scheduled_for: str  # UTC ISO, like the two below
    started_at: str
    finished_at: Optional[str]
