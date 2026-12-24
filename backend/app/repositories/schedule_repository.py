"""Schedule persistence (SQLite, same database file as analyses).

schedule_jobs holds the jobs set up on the schedule page. Each one stores the
next time it is due, which is how a restarted backend notices the runs it
missed. schedule_runs is the log of what ran and how it went.

Times are UTC ISO strings with second precision, so string order is time order.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from app.core.config import get_settings
from app.models.schedule import JobRecord, JobRunRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schedule_jobs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    enabled       INTEGER NOT NULL,
    catch_up      INTEGER NOT NULL,
    schedule_json TEXT NOT NULL,
    task_json     TEXT NOT NULL,
    next_run_at   TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schedule_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id        INTEGER NOT NULL,
    job_name      TEXT NOT NULL,
    trigger       TEXT NOT NULL,
    status        TEXT NOT NULL,
    message       TEXT,
    scheduled_for TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    finished_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_schedule_runs_job ON schedule_runs (job_id, id);
"""

_STALE_ERROR = "伺服器重啟,執行中斷"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(get_settings().db_file)
    conn.row_factory = sqlite3.Row
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db() -> bool:
    """Create the tables; returns True when this database had no schedule yet."""
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        is_new = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schedule_jobs'"
        ).fetchone() is None
        conn.executescript(_SCHEMA)
        return is_new


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def _to_job(row: sqlite3.Row) -> JobRecord:
    return JobRecord(**{**dict(row), "enabled": bool(row["enabled"]), "catch_up": bool(row["catch_up"])})


def list_jobs() -> list[JobRecord]:
    with closing(_conn()) as conn:
        return [_to_job(row) for row in conn.execute("SELECT * FROM schedule_jobs ORDER BY id")]


def get_job(job_id: int) -> JobRecord | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM schedule_jobs WHERE id = ?", (job_id,)).fetchone()
        return _to_job(row) if row else None


def insert_job(
    *, name: str, enabled: bool, catch_up: bool, schedule_json: str, task_json: str, next_run_at: str | None
) -> int:
    now = _now()
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """INSERT INTO schedule_jobs
               (name, enabled, catch_up, schedule_json, task_json, next_run_at, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, enabled, catch_up, schedule_json, task_json, next_run_at, now, now),
        )
        return int(cur.lastrowid)


def update_job(
    job_id: int,
    *, name: str, enabled: bool, catch_up: bool, schedule_json: str, task_json: str, next_run_at: str | None,
) -> bool:
    """Replace a job's settings; returns False when it doesn't exist."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """UPDATE schedule_jobs
               SET name = ?, enabled = ?, catch_up = ?, schedule_json = ?, task_json = ?,
                   next_run_at = ?, updated_at = ?
               WHERE id = ?""",
            (name, enabled, catch_up, schedule_json, task_json, next_run_at, _now(), job_id),
        )
        return cur.rowcount > 0


def delete_job(job_id: int) -> bool:
    """Delete a job; its past runs stay in the log."""
    with closing(_conn()) as conn, conn:
        return conn.execute("DELETE FROM schedule_jobs WHERE id = ?", (job_id,)).rowcount > 0


def due_jobs(now: str) -> list[JobRecord]:
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT * FROM schedule_jobs WHERE next_run_at <= ? ORDER BY next_run_at, id", (now,)
        ).fetchall()
        return [_to_job(row) for row in rows]


def claim(job: JobRecord, next_run_at: str | None) -> bool:
    """Take a due run by moving the job on to its next time; a job with none left turns off.

    Returns False when the job changed since it was read, e.g. a second backend
    on the same database already took this run.
    """
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            "UPDATE schedule_jobs SET next_run_at = ?, enabled = ? WHERE id = ? AND next_run_at = ?",
            (next_run_at, next_run_at is not None, job.id, job.next_run_at),
        )
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------

def create_run(job: JobRecord, trigger: str, scheduled_for: str) -> int | None:
    """Log a run as 'queued' and return its id, or None while the job's previous run isn't finished."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """INSERT INTO schedule_runs (job_id, job_name, trigger, status, scheduled_for, started_at)
               SELECT ?, ?, ?, 'queued', ?, ?
               WHERE NOT EXISTS (
                   SELECT 1 FROM schedule_runs WHERE job_id = ? AND status IN ('queued', 'running')
               )""",
            (job.id, job.name, trigger, scheduled_for, _now(), job.id),
        )
        return int(cur.lastrowid) if cur.rowcount else None


def start_run(run_id: int) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            "UPDATE schedule_runs SET status = 'running', started_at = ? WHERE id = ?", (_now(), run_id)
        )


def log_skipped(job: JobRecord, scheduled_for: str, reason: str) -> None:
    now = _now()
    with closing(_conn()) as conn, conn:
        conn.execute(
            """INSERT INTO schedule_runs
               (job_id, job_name, trigger, status, message, scheduled_for, started_at, finished_at)
               VALUES (?, ?, 'schedule', 'skipped', ?, ?, ?, ?)""",
            (job.id, job.name, reason, scheduled_for, now, now),
        )


def finish_run(run_id: int, status: str, message: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            "UPDATE schedule_runs SET status = ?, message = ?, finished_at = ? WHERE id = ?",
            (status, message, _now(), run_id),
        )


def fail_stale_running() -> int:
    """Mark runs cut off (or never begun) because of a crash or restart as failed (called on startup)."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """UPDATE schedule_runs SET status = 'failed', message = ?, finished_at = ?
               WHERE status IN ('queued', 'running')""",
            (_STALE_ERROR, _now()),
        )
        return int(cur.rowcount)


def get_run(run_id: int) -> JobRunRecord | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM schedule_runs WHERE id = ?", (run_id,)).fetchone()
        return JobRunRecord(**dict(row)) if row else None


def list_runs(limit: int) -> list[JobRunRecord]:
    """Newest first."""
    with closing(_conn()) as conn:
        rows = conn.execute("SELECT * FROM schedule_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [JobRunRecord(**dict(row)) for row in rows]


def latest_runs() -> dict[int, JobRunRecord]:
    """Job id -> its most recent run."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT * FROM schedule_runs WHERE id IN (SELECT MAX(id) FROM schedule_runs GROUP BY job_id)"
        ).fetchall()
        return {row["job_id"]: JobRunRecord(**dict(row)) for row in rows}
