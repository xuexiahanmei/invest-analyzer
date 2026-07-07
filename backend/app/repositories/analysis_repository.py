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
    trigger    TEXT NOT NULL
);
"""


def _conn() -> sqlite3.Connection:
    # Each connection is opened and used within a single call (never shared
    # across threads), so check_same_thread=False is unnecessary here.
    conn = sqlite3.connect(get_settings().db_file)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        # WAL persists in the db file itself, so concurrent writes from the
        # scheduler and manual analyses are safer once this has run once.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(_SCHEMA)


def save(market, symbols, strategy, model, result, cost_usd, trigger) -> int:
    syms = ", ".join(symbols) if isinstance(symbols, list) else str(symbols)
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        cur = conn.execute(
            """INSERT INTO analyses
               (created_at, market, symbols, strategy, model, result, cost_usd, trigger)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                market, syms, strategy, model, result, cost_usd, trigger,
            ),
        )
        return int(cur.lastrowid)


def list_recent(limit: int = 50) -> list[dict]:
    """Return recent analyses for list views, without the (often multi-KB) result."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            """SELECT id, created_at, market, symbols, strategy, model, cost_usd, trigger
               FROM analyses ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get(analysis_id: int) -> Analysis | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        return Analysis(**dict(row)) if row else None
