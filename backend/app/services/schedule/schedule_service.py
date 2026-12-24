"""Scheduled jobs: set up on the schedule page, started by core.scheduler.

Every enabled job stores the next time it is due. The scheduler thread calls
run_due() every few seconds; a due job is moved on to its following time first
and then runs in the background. Jobs due together run one after another.

A job found overdue means the backend was off, or the computer asleep, when its
time came. However many times it missed, it runs once now if catch_up is on,
and otherwise only leaves a 'skipped' entry in the run log.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from pydantic import ValidationError

from app.core.config import CONFIG_DIR, load_yaml
from app.exceptions import AppError, BadRequestError, NotFoundError
from app.models.schedule import JobRecord, JobRunRecord
from app.repositories import schedule_repository
from app.schemas.schedule import JobIn, JobOut, JobRunOut
from app.services.schedule import tasks, timing

log = logging.getLogger("invest.schedule_service")

# The scheduler checks every few seconds, so a run later than this was missed.
ON_TIME = timedelta(minutes=2)
# The backend has only just started or the computer woken up: let the network come back first.
CATCH_UP_DELAY_SECONDS = 60


class _Run(NamedTuple):
    """A run in the log ('queued') whose job hasn't been started yet."""

    id: int
    job: JobOut
    trigger: str  # schedule | catch_up | manual


def init() -> None:
    """Create the tables. A new database starts with the jobs in config/schedule.yaml."""
    if not schedule_repository.init_db():
        return
    for item in load_yaml(CONFIG_DIR / "schedule.yaml").get("jobs") or []:
        try:
            schedule_repository.insert_job(**_to_columns(JobIn.model_validate(item)))
        except (ValidationError, AppError) as e:
            log.warning("Skipped a job in config/schedule.yaml (%s): %s", item.get("name"), e)


# ---------------------------------------------------------------------------
# The schedule page
# ---------------------------------------------------------------------------

def list_jobs() -> list[JobOut]:
    last_runs = schedule_repository.latest_runs()
    return [_to_job(record, last_runs.get(record.id)) for record in schedule_repository.list_jobs()]


def create_job(job: JobIn) -> JobOut:
    _check(job)
    return _read(schedule_repository.insert_job(**_to_columns(job)))


def update_job(job_id: int, job: JobIn) -> JobOut:
    _check(job)
    if not schedule_repository.update_job(job_id, **_to_columns(job)):
        raise NotFoundError("找不到該排程")
    return _read(job_id)


def delete_job(job_id: int) -> None:
    if not schedule_repository.delete_job(job_id):
        raise NotFoundError("找不到該排程")


def list_runs(limit: int) -> list[JobRunOut]:
    return [_to_run(record) for record in schedule_repository.list_runs(limit)]


def run_now(job_id: int) -> JobRunOut:
    """Start a job right away, enabled or not; its next scheduled time stays as it is."""
    record = schedule_repository.get_job(job_id)
    if record is None:
        raise NotFoundError("找不到該排程")
    run = _queue(record, "manual", datetime.now(timezone.utc))
    if run is None:
        raise BadRequestError("這個排程正在執行中,請等它跑完")
    _start([run])
    return _to_run(schedule_repository.get_run(run.id))


def _check(job: JobIn) -> None:
    """A job that is switched off may stay incomplete, e.g. while its data source has no key."""
    if job.enabled:
        tasks.validate(job.task)


def _read(job_id: int) -> JobOut:
    record = schedule_repository.get_job(job_id)
    return _to_job(record, schedule_repository.latest_runs().get(job_id))


# ---------------------------------------------------------------------------
# The scheduler thread
# ---------------------------------------------------------------------------

def run_due(now: datetime) -> None:
    """Start every job whose time has come.

    After a break everything missed is due at once, so the jobs found together
    share one thread instead of all calling Yahoo and the AI at the same moment.
    """
    due: list[_Run] = []
    try:
        for record in schedule_repository.due_jobs(_iso(now)):
            job = _to_job(record)
            slot, upcoming = timing.due_run(job.schedule, datetime.fromisoformat(record.next_run_at), now)
            if not schedule_repository.claim(record, _iso(upcoming) if upcoming else None):
                continue
            is_late = now - slot > ON_TIME
            if is_late and not job.catch_up:
                schedule_repository.log_skipped(record, _iso(slot), "時間到的時候後端沒開,未補跑")
            elif run := _queue(record, "catch_up" if is_late else "schedule", slot):
                due.append(run)
            else:
                schedule_repository.log_skipped(record, _iso(slot), "上一次還沒跑完")
    finally:  # an error halfway must not strand the runs already queued
        if due:
            _start(due)


def _queue(record: JobRecord, trigger: str, scheduled_for: datetime) -> _Run | None:
    """Log a run that is about to start; None if the job's previous run isn't finished."""
    job = _to_job(record)
    run_id = schedule_repository.create_run(record, trigger, _iso(scheduled_for))
    return None if run_id is None else _Run(run_id, job, trigger)


def _start(runs: list[_Run]) -> None:
    """Do the runs one after another on a new thread."""
    threading.Thread(target=_execute_all, args=(runs,), daemon=True).start()


def _execute_all(runs: list[_Run]) -> None:
    if any(run.trigger == "catch_up" for run in runs):
        time.sleep(CATCH_UP_DELAY_SECONDS)
    # The market scan goes last: its thousands of requests can make Yahoo refuse
    # the few that the other jobs need.
    for run in sorted(runs, key=lambda run: run.job.task.kind == "vcp_scan"):
        _execute(*run)


def _execute(run_id: int, job: JobOut, trigger: str) -> None:
    """Do the job's task and log the outcome. Errors are logged, never raised: there
    is no caller left to catch them on this thread."""
    log.info("Running scheduled job: %s", job.name)
    try:
        schedule_repository.start_run(run_id)
        summary = tasks.run(job.task, _analysis_trigger(job, trigger))
    except AppError as e:  # already carries a readable message
        log.warning("Scheduled job %s failed: %s", job.name, e.message)
        schedule_repository.finish_run(run_id, "failed", e.message)
    except Exception as e:  # noqa: BLE001
        log.exception("Scheduled job %s failed", job.name)
        schedule_repository.finish_run(run_id, "failed", str(e))
    else:
        schedule_repository.finish_run(run_id, "succeeded", summary)


def _analysis_trigger(job: JobOut, run_trigger: str) -> str:
    """How the job's analyses are labelled: manual | schedule | event (a one-time job)."""
    if run_trigger == "manual":
        return "manual"
    return "event" if job.schedule.type == "once" else "schedule"


# ---------------------------------------------------------------------------
# Rows <-> DTOs
# ---------------------------------------------------------------------------

def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _to_columns(job: JobIn) -> dict:
    return {
        "name": job.name,
        "enabled": job.enabled,
        "catch_up": job.catch_up,
        "schedule_json": job.schedule.model_dump_json(),
        "task_json": job.task.model_dump_json(),
        "next_run_at": _first_run(job) if job.enabled else None,
    }


def _first_run(job: JobIn) -> str:
    upcoming = timing.next_run(job.schedule, datetime.now(timezone.utc))
    if upcoming is None:
        raise BadRequestError("執行時間已經過了,請選未來的時間")
    return _iso(upcoming)


def _to_job(record: JobRecord, last_run: JobRunRecord | None = None) -> JobOut:
    return JobOut(
        id=record.id,
        name=record.name,
        enabled=record.enabled,
        catch_up=record.catch_up,
        schedule=json.loads(record.schedule_json),
        task=json.loads(record.task_json),
        next_run_at=record.next_run_at,
        last_run=_to_run(last_run) if last_run else None,
    )


def _to_run(record: JobRunRecord) -> JobRunOut:
    return JobRunOut(**asdict(record))
