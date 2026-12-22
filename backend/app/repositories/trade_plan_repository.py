"""Trade plan persistence (SQLite, same database file as analyses).

Three tables: trade_plans holds the AI's answer, plan_outcomes what happened
after it (written by plan_outcome_service, at most one row per plan), and
trade_plan_meta small key/value state such as the last scorecard refresh.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import astuple, fields
from datetime import datetime, timezone

from app.core.config import get_settings
from app.models.trade_plan import PlanOutcome, TradePlanRecord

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
CREATE TABLE IF NOT EXISTS plan_outcomes (
    plan_id      INTEGER PRIMARY KEY REFERENCES trade_plans (id),
    status       TEXT NOT NULL,
    filled_at    TEXT,
    fill_price   REAL,
    tp1_hit      INTEGER NOT NULL DEFAULT 0,
    exit_at      TEXT,
    exit_price   REAL,
    exit_reason  TEXT,
    r_multiple   REAL,
    last_bar     TEXT,
    evaluated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trade_plan_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

_STALE_ERROR = "伺服器重啟,分析中斷"

# List rows carry the outcome's status and R so the history can show results.
_LIST_SELECT = """
SELECT p.id, p.created_at, p.symbol, p.market, p.interval, p.strategy, p.model,
       p.status, p.direction, o.status AS outcome, o.r_multiple
FROM trade_plans p LEFT JOIN plan_outcomes o ON o.plan_id = p.id
"""

_OUTCOME_COLUMNS = [f.name for f in fields(PlanOutcome)]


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
                f"{_LIST_SELECT} WHERE p.symbol = ? ORDER BY p.id DESC LIMIT ?",
                (symbol, limit),
            ).fetchall()
        else:
            rows = conn.execute(f"{_LIST_SELECT} ORDER BY p.id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def get(plan_id: int) -> TradePlanRecord | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM trade_plans WHERE id = ?", (plan_id,)).fetchone()
        return TradePlanRecord(**dict(row)) if row else None


def list_succeeded() -> list[TradePlanRecord]:
    """Every plan that produced an answer, oldest first."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT * FROM trade_plans WHERE status = 'succeeded' ORDER BY id"
        ).fetchall()
        return [TradePlanRecord(**dict(r)) for r in rows]


def save_outcome(plan_id: int, outcome: PlanOutcome) -> None:
    """Insert or replace a plan's outcome, stamping evaluated_at with now."""
    outcome.evaluated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    columns = ", ".join(_OUTCOME_COLUMNS)
    placeholders = ", ".join("?" for _ in _OUTCOME_COLUMNS)
    with closing(_conn()) as conn, conn:
        conn.execute(
            f"INSERT OR REPLACE INTO plan_outcomes (plan_id, {columns}) VALUES (?, {placeholders})",
            (plan_id, *astuple(outcome)),
        )


def get_outcome(plan_id: int) -> PlanOutcome | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM plan_outcomes WHERE plan_id = ?", (plan_id,)).fetchone()
        return _to_outcome(row) if row else None


def outcomes_by_plan() -> dict[int, PlanOutcome]:
    with closing(_conn()) as conn:
        rows = conn.execute("SELECT * FROM plan_outcomes").fetchall()
        return {row["plan_id"]: _to_outcome(row) for row in rows}


def set_meta(key: str, value: str) -> None:
    with closing(_conn()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO trade_plan_meta (key, value) VALUES (?, ?)", (key, value))


def get_meta(key: str) -> str | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT value FROM trade_plan_meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def _to_outcome(row: sqlite3.Row) -> PlanOutcome:
    values = {col: row[col] for col in _OUTCOME_COLUMNS}
    values["tp1_hit"] = bool(values["tp1_hit"])  # stored as 0 / 1
    return PlanOutcome(**values)
