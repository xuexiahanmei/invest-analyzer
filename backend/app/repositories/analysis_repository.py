"""Analysis persistence (SQLite)."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from app.core.config import get_settings
from app.models.analysis import Analysis

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    market     TEXT NOT NULL,
    symbols    TEXT NOT NULL,
    strategy   TEXT NOT NULL,
    model      TEXT NOT NULL,
    result     TEXT NOT NULL,
    cost_usd   REAL,
    trigger    TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'succeeded',
    error      TEXT,
    data_source TEXT NOT NULL DEFAULT 'yfinance'
);
"""

# Stale 'running' rows (left behind by a crash/restart) are reported with this
# message so the UI can show something meaningful instead of spinning forever.
_STALE_ERROR = "伺服器重啟,分析中斷"


def _conn() -> sqlite3.Connection:
    # Each connection is opened and used within a single call (never shared
    # across threads), so check_same_thread=False is unnecessary here.
    conn = sqlite3.connect(get_settings().db_file)
    conn.row_factory = sqlite3.Row
    return conn


def _existing_columns(conn: sqlite3.Connection) -> set[str]:
    return {row["name"] for row in conn.execute("PRAGMA table_info(analyses)").fetchall()}


def init_db() -> None:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        # WAL persists in the db file itself, so concurrent writes from the
        # scheduler and manual analyses are safer once this has run once.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(_SCHEMA)

        # Schema evolution for databases created before status/error existed.
        # Old rows have no way to be "in progress" (the app was synchronous),
        # so they are treated as already completed via the column default.
        cols = _existing_columns(conn)
        if "status" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN status TEXT NOT NULL DEFAULT 'succeeded'")
        if "error" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN error TEXT")
        if "data_source" not in cols:
            conn.execute(
                "ALTER TABLE analyses ADD COLUMN data_source TEXT NOT NULL DEFAULT 'yfinance'"
            )


def create_running(market, symbols, strategy, model, trigger, data_source: str = "yfinance") -> int:
    """Insert a new analysis row in the 'running' state and return its id.

    result/cost_usd/error start empty; the background execution (or the
    scheduler's blocking run) fills them in via finish()/fail().
    """
    syms = ", ".join(symbols) if isinstance(symbols, list) else str(symbols)
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        cur = conn.execute(
            """INSERT INTO analyses
               (created_at, market, symbols, strategy, model, result, cost_usd, trigger, status, error, data_source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                market, syms, strategy, model, "", None, trigger, "running", None, data_source,
            ),
        )
        return int(cur.lastrowid)


def finish(analysis_id: int, result: str, cost_usd: float | None) -> None:
    """Mark a running analysis as succeeded and store its result."""
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        conn.execute(
            "UPDATE analyses SET status = 'succeeded', result = ?, cost_usd = ? WHERE id = ?",
            (result, cost_usd, analysis_id),
        )


def fail(analysis_id: int, error: str) -> None:
    """Mark a running analysis as failed and store the error message."""
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        conn.execute(
            "UPDATE analyses SET status = 'failed', error = ? WHERE id = ?",
            (error, analysis_id),
        )


def fail_stale_running() -> int:
    """Mark any rows left in 'running' as failed (called once on startup).

    A row can only be stuck in 'running' if the process died mid-analysis
    (e.g. server restart), since normal completion always calls finish()/fail().
    Returns the number of rows updated.
    """
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        cur = conn.execute(
            "UPDATE analyses SET status = 'failed', error = ? WHERE status = 'running'",
            (_STALE_ERROR,),
        )
        return int(cur.rowcount)


def list_recent(limit: int = 50) -> list[dict]:
    """Return recent analyses for list views, without the (often multi-KB) result."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            """SELECT id, created_at, market, symbols, strategy, model, cost_usd, trigger, status, data_source
               FROM analyses ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get(analysis_id: int) -> Analysis | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        return Analysis(**dict(row)) if row else None
