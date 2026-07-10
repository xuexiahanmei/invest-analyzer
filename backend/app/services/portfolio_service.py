"""Paper-portfolio logic: import signal positions, replay daily bars to
settle stop-losses, mark confirm touches, track market value, and benchmark
each position's window against SPY.

Simulation rules (agreed with the frontend):

- Entry is the close of entry_date. A missing entry_price is backfilled on
  refresh from entry_date's close; if that day has no bar, the first later
  trading day's close is used, entry_date is rewritten to that day and the
  shift is appended to note.
- Stop-loss: on any trading day AFTER entry_date whose low <= invalid the
  position becomes 'stopped' with exit_price=invalid / exit_reason='invalid'
  (conservative: a same-day confirm touch still stops). invalid=None never
  stops.
- confirm: any day whose high >= confirm sets confirm_touched (mark only,
  never an exit).
- SPY benchmark: spy_entry is SPY's close at the entry date (first SPY bar at
  or after it); spy_exit holds SPY's close at the position's window end --
  the latest close while open (updated each refresh), frozen at exit_date's
  close once stopped, so stopped positions compare over the same window.

refresh() never lets one bad symbol fail the batch: a symbol with no data is
simply skipped (its stored state, including note, is left untouched).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone

import pandas as pd

from app.core.config import get_settings
from app.exceptions import BadRequestError, NotFoundError
from app.repositories import portfolio_repository
from app.services import providers
from app.services.providers.base import Provider

log = logging.getLogger("invest.portfolio_service")

_VALID_MARKETS = {"us", "crypto", "tw"}
_SPY = "SPY"
_REFRESHED_AT_KEY = "refreshed_at"


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------

def _validate_entry_date(value: str) -> bool:
    """Strict YYYY-MM-DD: parseable and round-trips (rejects '2025-6-1')."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except ValueError:
        return False


def import_positions(items: list[dict]) -> dict:
    """Validate and insert positions; returns {"imported": n, "skipped": m}."""
    cleaned: list[dict] = []
    for i, item in enumerate(items, start=1):
        source = (item.get("source") or "").strip()
        symbol = (item.get("symbol") or "").strip()
        market = (item.get("market") or "us").strip()
        entry_date = (item.get("entry_date") or "").strip()

        if not source:
            raise BadRequestError(f"第 {i} 筆:source 不可為空")
        if not symbol:
            raise BadRequestError(f"第 {i} 筆:symbol 不可為空")
        if market not in _VALID_MARKETS:
            raise BadRequestError(
                f"第 {i} 筆:market '{market}' 不合法(可用:us / crypto / tw)"
            )
        if not _validate_entry_date(entry_date):
            raise BadRequestError(
                f"第 {i} 筆:entry_date '{item.get('entry_date')}' 格式須為 YYYY-MM-DD"
            )

        cleaned.append(
            {
                "source": source,
                "symbol": symbol,
                "market": market,
                "entry_date": entry_date,
                "entry_price": item.get("entry_price"),
                "confirm": item.get("confirm"),
                "invalid": item.get("invalid"),
                "note": item.get("note"),
            }
        )

    imported, skipped = portfolio_repository.bulk_insert(cleaned)
    return {"imported": imported, "skipped": skipped}


# ---------------------------------------------------------------------------
# Refresh (fetch bars -> replay rules -> write back)
# ---------------------------------------------------------------------------

def _resolve_provider() -> Provider:
    name = get_settings().data_provider
    provider = providers.get_provider(name)
    if provider is None:
        available = ", ".join(sorted(providers.PROVIDERS))
        raise BadRequestError(f"未知的資料來源 '{name}'。可用來源:{available}")
    if not provider.is_ready():
        raise BadRequestError(f"資料來源 '{provider.name}' 尚未設定金鑰,請檢查 .env 對應設定")
    return provider


def _to_bars(df: pd.DataFrame | None) -> list[dict] | None:
    """Normalize a provider DataFrame to ascending [{date, high, low, close}].

    Rows without a real close are dropped; a missing/NaN high or low becomes
    None (that day then simply can't trigger a confirm/stop touch).
    """
    if df is None or df.empty or "Close" not in df.columns:
        return None
    bars: list[dict] = []
    for idx, row in df.iterrows():
        close = row.get("Close")
        if pd.isna(close):
            continue
        high = row.get("High")
        low = row.get("Low")
        bars.append(
            {
                "date": pd.Timestamp(idx).strftime("%Y-%m-%d"),
                "high": float(high) if high is not None and pd.notna(high) else None,
                "low": float(low) if low is not None and pd.notna(low) else None,
                "close": float(close),
            }
        )
    bars.sort(key=lambda b: b["date"])
    return bars or None


def _fetch_bars(provider: Provider, open_positions: list[dict]) -> dict[str, dict[str, list[dict] | None]]:
    """Fetch daily bars grouped by market; SPY rides along with the us batch.

    period_days covers back to the earliest open entry_date (+10 days slack);
    a whole-group fetch failure is logged and treated as "no data" so the
    other markets still refresh.
    """
    earliest = min(p["entry_date"] for p in open_positions)
    period_days = (date.today() - datetime.strptime(earliest, "%Y-%m-%d").date()).days + 10
    period_days = max(period_days, 10)  # guard against future-dated entries

    by_market: dict[str, set[str]] = {}
    for p in open_positions:
        by_market.setdefault(p["market"], set()).add(p["symbol"])
    by_market.setdefault("us", set()).add(_SPY)

    out: dict[str, dict[str, list[dict] | None]] = {}
    for market, symbols in by_market.items():
        try:
            frames = provider.fetch_all(market, sorted(symbols), period_days, "1d")
        except Exception as e:  # noqa: BLE001 -- one market must not sink the rest
            log.warning("行情抓取失敗(market=%s):%s", market, e)
            frames = {}
        out[market] = {sym: _to_bars(df) for sym, df in frames.items()}
    return out


def _spy_close_on_or_after(spy_bars: list[dict], date_str: str) -> float | None:
    for bar in spy_bars:
        if bar["date"] >= date_str:
            return bar["close"]
    return None


def _spy_close_on_or_before(spy_bars: list[dict], date_str: str) -> float | None:
    for bar in reversed(spy_bars):
        if bar["date"] <= date_str:
            return bar["close"]
    return None


def _replay_position(pos: dict, bars: list[dict] | None, spy_bars: list[dict]) -> dict:
    """Apply the simulation rules to one open position; returns fields to write.

    An empty dict means "no data usable yet" and the position is left as-is.
    """
    if not bars:
        return {}

    entry_date = pos["entry_date"]
    entry_price = pos["entry_price"]
    fields: dict = {}

    # Bars from the entry day onward; pre-entry history is irrelevant.
    window = [b for b in bars if b["date"] >= entry_date]
    if not window:
        return {}

    if entry_price is None:
        # Backfill entry from entry_date's close; if that day had no bar, the
        # first later trading day becomes the real entry (rewritten + noted).
        entry_bar = window[0]
        entry_price = entry_bar["close"]
        fields["entry_price"] = entry_price
        if entry_bar["date"] != entry_date:
            shift_note = f"進場日 {entry_date} 無交易資料,順延至 {entry_bar['date']}"
            fields["note"] = f"{pos['note']};{shift_note}" if pos["note"] else shift_note
            entry_date = entry_bar["date"]
            fields["entry_date"] = entry_date

    confirm = pos["confirm"]
    invalid = pos["invalid"]
    confirm_touched = bool(pos["confirm_touched"])
    stop_bar: dict | None = None
    for bar in window:
        # Mark the confirm touch before the stop check so a day touching both
        # is recorded as touched yet still exits at the stop (conservative).
        if confirm is not None and bar["high"] is not None and bar["high"] >= confirm:
            confirm_touched = True
        # Stops only count strictly AFTER the entry day (entry is at its close).
        if (
            bar["date"] > entry_date
            and invalid is not None
            and bar["low"] is not None
            and bar["low"] <= invalid
        ):
            stop_bar = bar
            break
    fields["confirm_touched"] = 1 if confirm_touched else 0

    if stop_bar is not None:
        fields.update(
            status="stopped",
            exit_date=stop_bar["date"],
            exit_price=invalid,
            exit_reason="invalid",
            # The position's window ends at the stop day; freeze last_* there.
            last_price=stop_bar["close"],
            last_date=stop_bar["date"],
        )
        spy_end = _spy_close_on_or_before(spy_bars, stop_bar["date"])
    else:
        last_bar = window[-1]
        fields.update(last_price=last_bar["close"], last_date=last_bar["date"])
        spy_end = spy_bars[-1]["close"] if spy_bars else None

    # spy_exit = SPY close at the window end (frozen at exit_date once stopped).
    if spy_end is not None:
        fields["spy_exit"] = spy_end
    if pos["spy_entry"] is None:
        spy_entry = _spy_close_on_or_after(spy_bars, entry_date)
        if spy_entry is not None:
            fields["spy_entry"] = spy_entry

    return fields


def refresh() -> dict:
    """Fetch the latest bars, settle stops, update market values; returns the snapshot."""
    positions = portfolio_repository.list_all()
    open_positions = [p for p in positions if p["status"] == "open"]

    if open_positions:
        provider = _resolve_provider()
        bars_by_market = _fetch_bars(provider, open_positions)
        spy_bars = bars_by_market.get("us", {}).get(_SPY) or []
        for pos in open_positions:
            sym_bars = bars_by_market.get(pos["market"], {}).get(pos["symbol"])
            fields = _replay_position(pos, sym_bars, spy_bars)
            if fields:
                portfolio_repository.update_market_state(pos["id"], **fields)

    portfolio_repository.set_meta(
        _REFRESHED_AT_KEY, datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    return snapshot()


# ---------------------------------------------------------------------------
# Snapshot (GET payload, incl. summary)
# ---------------------------------------------------------------------------

def _return_pct(row: dict) -> float | None:
    """Percent return: stopped uses exit_price, open uses last_price."""
    entry = row["entry_price"]
    if not entry:  # None (not refreshed yet) or 0 (guards division)
        return None
    end = row["exit_price"] if row["status"] == "stopped" else row["last_price"]
    if end is None:
        return None
    return (end / entry - 1) * 100


def _spy_return_pct(row: dict) -> float | None:
    """SPY return over the same window (spy_exit is frozen for stopped rows)."""
    if not row["spy_entry"] or row["spy_exit"] is None:
        return None
    return (row["spy_exit"] / row["spy_entry"] - 1) * 100


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _win_rate(returns: list[float]) -> float | None:
    """Share of positive returns among positions that have a return."""
    if not returns:
        return None
    return sum(1 for r in returns if r > 0) / len(returns) * 100


def _summary(rows: list[dict]) -> dict:
    returns = [r for r in (_return_pct(row) for row in rows) if r is not None]
    spy_returns = [r for r in (_spy_return_pct(row) for row in rows) if r is not None]
    avg_return = _mean(returns)
    avg_spy = _mean(spy_returns)

    by_source = []
    for source in sorted({row["source"] for row in rows}):
        group = [row for row in rows if row["source"] == source]
        group_returns = [r for r in (_return_pct(row) for row in group) if r is not None]
        by_source.append(
            {
                "source": source,
                "count": len(group),
                "avg_return_pct": _mean(group_returns),
                "win_rate_pct": _win_rate(group_returns),
            }
        )

    return {
        "count": len(rows),
        "open": sum(1 for row in rows if row["status"] == "open"),
        "stopped": sum(1 for row in rows if row["status"] == "stopped"),
        "avg_return_pct": avg_return,
        "win_rate_pct": _win_rate(returns),
        "avg_spy_return_pct": avg_spy,
        "vs_spy_pp": (avg_return - avg_spy) if avg_return is not None and avg_spy is not None else None,
        "by_source": by_source,
    }


def _position_out(row: dict) -> dict:
    """Shape one DB row into the API contract (spy_* stays internal)."""
    return {
        "id": row["id"],
        "source": row["source"],
        "symbol": row["symbol"],
        "market": row["market"],
        "entry_date": row["entry_date"],
        "entry_price": row["entry_price"],
        "confirm": row["confirm"],
        "invalid": row["invalid"],
        "status": row["status"],
        "exit_date": row["exit_date"],
        "exit_price": row["exit_price"],
        "exit_reason": row["exit_reason"],
        "last_price": row["last_price"],
        "last_date": row["last_date"],
        "confirm_touched": bool(row["confirm_touched"]),
        "return_pct": _return_pct(row),
        "note": row["note"],
    }


def snapshot() -> dict:
    """Assemble the GET /api/portfolio payload (summary + positions + refreshed_at)."""
    rows = portfolio_repository.list_all()
    return {
        "summary": _summary(rows),
        "positions": [_position_out(row) for row in rows],
        "refreshed_at": portfolio_repository.get_meta(_REFRESHED_AT_KEY),
    }


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

def delete_position(position_id: int) -> None:
    if not portfolio_repository.delete(position_id):
        raise NotFoundError("找不到該部位")
