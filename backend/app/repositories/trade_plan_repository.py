"""Trade plan persistence (SQLite, same database file as analyses)."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from app.core.config import get_settings
from app.models.trade_plan import TradePlanRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trade_plans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    symbol      TEXT NOT NULL,
    market      TEXT NOT NULL,
    interval    TEXT NOT NULL,
    strategy    TEXT NOT NULL,
    model       TEXT NOT NULL,
    data_source TEXT NOT NULL,
    status      TEXT NOT NULL,
    error       TEXT,
    direction   TEXT,
    plan_json   TEXT,
    last_close  REAL,
    as_of       TEXT,
    cost_usd    REAL
);
CREATE INDEX IF NOT EXISTS idx_trade_plans_symbol ON trade_plans (symbol, id);
"""

_STALE_ERROR = "伺服器重啟,分析中斷"

_LIST_COLUMNS = "id, created_at, symbol, market, interval, strategy, model, status, direction"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(get_settings().db_file)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        conn.executescript(_SCHEMA)


def create_running(
    symbol: str, market: str, interval: str, strategy: str, model: str, data_source: str
) -> int:
    """Insert a plan row in the 'running' state and return its id."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            """INSERT INTO trade_plans
               (created_at, symbol, market, interval, strategy, model, data_source, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'running')""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                symbol, market, interval, strategy, model, data_source,
            ),
        )
        return int(cur.lastrowid)


def finish(
    plan_id: int,
    *,
    direction: str,
    plan_json: str,
    last_close: float,
    as_of: str,
    cost_usd: float | None,
) -> None:
    """Mark a running plan as succeeded and store the AI's answer."""
    with closing(_conn()) as conn, conn:
        conn.execute(
            """UPDATE trade_plans
               SET status = 'succeeded', direction = ?, plan_json = ?, last_close = ?, as_of = ?, cost_usd = ?
               WHERE id = ?""",
            (direction, plan_json, last_close, as_of, cost_usd, plan_id),
        )


def fail(plan_id: int, error: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute(
            "UPDATE trade_plans SET status = 'failed', error = ? WHERE id = ?",
            (error, plan_id),
        )


def fail_stale_running() -> int:
    """Mark rows left 'running' by a crash or restart as failed (called on startup)."""
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            "UPDATE trade_plans SET status = 'failed', error = ? WHERE status = 'running'",
            (_STALE_ERROR,),
        )
        return int(cur.rowcount)


def list_recent(symbol: str | None = None, limit: int = 30) -> list[dict]:
    """Newest first, without the plan body; optionally only one symbol."""
    with closing(_conn()) as conn:
        if symbol:
            rows = conn.execute(
                f"SELECT {_LIST_COLUMNS} FROM trade_plans WHERE symbol = ? ORDER BY id DESC LIMIT ?",
                (symbol, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {_LIST_COLUMNS} FROM trade_plans ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def get(plan_id: int) -> TradePlanRecord | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM trade_plans WHERE id = ?", (plan_id,)).fetchone()
        return TradePlanRecord(**dict(row)) if row else None
