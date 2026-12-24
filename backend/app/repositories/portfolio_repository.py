"""Paper-portfolio persistence (SQLite).

Same style as analysis_repository: one short-lived connection per call
(closing -> close, conn -> transaction), WAL enabled by init_db(). Besides
the positions table there is a tiny key-value meta table used to persist the
portfolio-level refreshed_at timestamp across restarts.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from app.core.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    source     TEXT NOT NULL,
    symbol     TEXT NOT NULL,
    market     TEXT NOT NULL DEFAULT 'us',
    direction  TEXT NOT NULL DEFAULT 'long',
    entry_date TEXT NOT NULL,
    entry_price REAL,
    confirm    REAL,
    invalid    REAL,
    target     REAL,
    status     TEXT NOT NULL DEFAULT 'open',
    exit_date  TEXT,
    exit_price REAL,
    exit_reason TEXT,
    last_price REAL,
    last_date  TEXT,
    confirm_touched INTEGER NOT NULL DEFAULT 0,
    note       TEXT,
    spy_entry  REAL,
    spy_exit   REAL
);
"""

_META_SCHEMA = """
CREATE TABLE IF NOT EXISTS portfolio_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# Columns refresh() is allowed to write back; anything else is a programmer
# error and raises instead of silently building bad SQL.
_UPDATABLE_COLUMNS = {
    "entry_date", "entry_price", "note",
    "status", "exit_date", "exit_price", "exit_reason",
    "last_price", "last_date", "confirm_touched",
    "spy_entry", "spy_exit",
}


def _conn() -> sqlite3.Connection:
    # Each connection is opened and used within a single call (never shared
    # across threads), so check_same_thread=False is unnecessary here.
    conn = sqlite3.connect(get_settings().db_file)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        # WAL persists in the db file itself; harmless if already enabled by
        # analysis_repository.init_db() (both tables share one db file).
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(_SCHEMA)
        conn.execute(_META_SCHEMA)

        # Databases created before shorts and take-profits: every old row is a long.
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(positions)")}
        if "direction" not in cols:
            conn.execute("ALTER TABLE positions ADD COLUMN direction TEXT NOT NULL DEFAULT 'long'")
        if "target" not in cols:
            conn.execute("ALTER TABLE positions ADD COLUMN target REAL")


def insert(item: dict) -> int:
    """Insert one position (duplicates allowed) and return its id."""
    with closing(_conn()) as conn, conn:
        return _insert(conn, item)


def _insert(conn: sqlite3.Connection, item: dict) -> int:
    cur = conn.execute(
        """INSERT INTO positions
           (created_at, source, symbol, market, direction, entry_date, entry_price,
            confirm, invalid, target, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            item["source"],
            item["symbol"],
            item["market"],
            item["direction"],
            item["entry_date"],
            item["entry_price"],
            item["confirm"],
            item["invalid"],
            item["target"],
            item["note"],
        ),
    )
    return int(cur.lastrowid)


def bulk_insert(items: list[dict]) -> tuple[int, int]:
    """Insert positions, skipping duplicates; returns (imported, skipped).

    A duplicate is an existing row with the same source+symbol+entry_date.
    The check runs inside the same transaction as the inserts, so duplicates
    within one batch are also caught.
    """
    imported = 0
    skipped = 0
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        for item in items:
            dup = conn.execute(
                "SELECT 1 FROM positions WHERE source = ? AND symbol = ? AND entry_date = ?",
                (item["source"], item["symbol"], item["entry_date"]),
            ).fetchone()
            if dup:
                skipped += 1
                continue
            _insert(conn, item)
            imported += 1
    return imported, skipped


def list_all() -> list[dict]:
    with closing(_conn()) as conn:
        rows = conn.execute("SELECT * FROM positions ORDER BY id").fetchall()
        return [dict(r) for r in rows]


def get(position_id: int) -> dict | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM positions WHERE id = ?", (position_id,)).fetchone()
        return dict(row) if row else None


def delete(position_id: int) -> bool:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        cur = conn.execute("DELETE FROM positions WHERE id = ?", (position_id,))
        return cur.rowcount > 0


def update_market_state(position_id: int, **fields) -> None:
    """Write back refresh results; accepts any subset of the updatable columns."""
    if not fields:
        return
    unknown = set(fields) - _UPDATABLE_COLUMNS
    if unknown:
        raise ValueError(f"non-updatable columns: {sorted(unknown)}")
    assignments = ", ".join(f"{col} = ?" for col in fields)
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        conn.execute(
            f"UPDATE positions SET {assignments} WHERE id = ?",
            (*fields.values(), position_id),
        )


def set_meta(key: str, value: str) -> None:
    with closing(_conn()) as conn, conn:  # closing -> close; conn -> transaction
        conn.execute(
            "INSERT INTO portfolio_meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_meta(key: str) -> str | None:
    with closing(_conn()) as conn:
        row = conn.execute("SELECT value FROM portfolio_meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None
