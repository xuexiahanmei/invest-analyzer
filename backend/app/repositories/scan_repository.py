"""VCP scan persistence (SQLite, same database file as analyses).

vcp_scans holds one row per run with the watch list it produced. vcp_breakouts
is the forward record: every breakout ever found, kept as first seen, so the
rules can be judged later on signals nobody has edited.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from app.core.config import get_settings
from app.models.scan import ScanRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS vcp_scans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    status        TEXT NOT NULL,
    progress      TEXT,
    error         TEXT,
    finished_at   TEXT,
    as_of         TEXT,
    universe_size INTEGER,
    setups_json   TEXT
);
CREATE TABLE IF NOT EXISTS vcp_breakouts (
    symbol         TEXT NOT NULL,
    day            TEXT NOT NULL,
    found_at       TEXT NOT NULL,
    candidate_json TEXT NOT NULL,
    PRIMARY KEY (symbol, day)
);
"""

_STALE_ERROR = "伺服器重啟,掃描中斷"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(get_settings().db_file)
    conn.row_factory = sqlite3.Row
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db() -> None:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        conn.executescript(_SCHEMA)


def create_running() -> int | None:
    """Insert a 'running' row and return its id, or None when a scan is already running."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """INSERT INTO vcp_scans (created_at, status)
               SELECT ?, 'running'
               WHERE NOT EXISTS (SELECT 1 FROM vcp_scans WHERE status = 'running')""",
            (_now(),),
        )
        return int(cur.lastrowid) if cur.rowcount else None


def set_progress(scan_id: int, progress: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute("UPDATE vcp_scans SET progress = ? WHERE id = ?", (progress, scan_id))


def finish(scan_id: int, *, as_of: str, universe_size: int, setups_json: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            """UPDATE vcp_scans
               SET status = 'succeeded', progress = NULL, finished_at = ?, as_of = ?,
                   universe_size = ?, setups_json = ?
               WHERE id = ?""",
            (_now(), as_of, universe_size, setups_json, scan_id),
        )


def fail(scan_id: int, error: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            """UPDATE vcp_scans SET status = 'failed', progress = NULL, finished_at = ?, error = ?
               WHERE id = ?""",
            (_now(), error, scan_id),
        )


def fail_stale_running() -> int:
    """Mark a scan left 'running' by a crash or restart as failed (called on startup)."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """UPDATE vcp_scans SET status = 'failed', progress = NULL, finished_at = ?, error = ?
               WHERE status = 'running'""",
            (_now(), _STALE_ERROR),
        )
        return int(cur.rowcount)


def get(scan_id: int) -> ScanRecord | None:
    return _one("SELECT * FROM vcp_scans WHERE id = ?", (scan_id,))


def latest() -> ScanRecord | None:
    """The most recent run, whatever its status."""
    return _one("SELECT * FROM vcp_scans ORDER BY id DESC LIMIT 1")


def latest_succeeded() -> ScanRecord | None:
    return _one("SELECT * FROM vcp_scans WHERE status = 'succeeded' ORDER BY id DESC LIMIT 1")


def _one(sql: str, params: tuple = ()) -> ScanRecord | None:
    with closing(_conn()) as conn:
        row = conn.execute(sql, params).fetchone()
        return ScanRecord(**dict(row)) if row else None


def record_breakouts(rows: list[tuple[str, str, str]]) -> None:
    """Store (symbol, day, candidate_json) rows; a breakout already on record stays as it was."""
    with closing(_conn()) as conn, conn:
        conn.executemany(
            """INSERT OR IGNORE INTO vcp_breakouts (symbol, day, found_at, candidate_json)
               VALUES (?, ?, ?, ?)""",
            [(symbol, day, _now(), candidate_json) for symbol, day, candidate_json in rows],
        )


def list_breakouts(limit: int) -> list[str]:
    """candidate_json of the recorded breakouts, newest day first."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT candidate_json FROM vcp_breakouts ORDER BY day DESC, symbol LIMIT ?", (limit,)
        ).fetchall()
        return [row["candidate_json"] for row in rows]
