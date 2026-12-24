"""Paper-portfolio logic: add or import positions (long or short), replay daily
bars to settle stop-losses and take-profits, close positions by hand, track
market value, and benchmark each position's window against SPY.

Simulation rules (agreed with the frontend; written for a long, a short mirrors them):

- Entry is the close of entry_date. A missing entry_price is backfilled on
  refresh from entry_date's close; if that day has no bar, the first later
  trading day's close is used, entry_date is rewritten to that day and the
  shift is appended to note.
- Stop-loss: on any trading day AFTER entry_date whose low <= invalid the
  position becomes 'stopped' with exit_price=invalid / exit_reason='invalid'.
  invalid=None never stops.
- Take-profit: on any trading day AFTER entry_date whose high >= target the
  position becomes 'closed' with exit_price=target / exit_reason='target'.
  A day that reaches both levels counts as stopped (conservative).
- Manual close: 'closed' at the given price and date, exit_reason='manual'.
- confirm: any day whose high >= confirm sets confirm_touched (mark only,
  never an exit).
- SPY benchmark: spy_entry is SPY's close at the entry date (first SPY bar at
  or after it); spy_exit holds SPY's close at the position's window end --
  the latest close while open (updated each refresh), frozen at exit_date's
  close after the exit, so closed positions compare over the same window.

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
from app.services import market_service, providers
from app.services.providers.base import Provider

log = logging.getLogger("invest.portfolio_service")

_VALID_MARKETS = {"us", "crypto", "tw"}
_VALID_DIRECTIONS = {"long", "short"}
_SPY = "SPY"
_REFRESHED_AT_KEY = "refreshed_at"


# ---------------------------------------------------------------------------
# Add / import
# ---------------------------------------------------------------------------

def _is_iso_date(value: str) -> bool:
    """Strict YYYY-MM-DD: parseable and round-trips (rejects '2025-6-1')."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except ValueError:
        return False


def _clean(item: dict) -> dict:
    """Validate one position and return exactly the fields the repository stores."""
    source = (item.get("source") or "").strip()
    symbol = (item.get("symbol") or "").strip()
    market = (item.get("market") or "us").strip()
    direction = (item.get("direction") or "long").strip()
    entry_date = (item.get("entry_date") or "").strip()

    if not source:
        raise BadRequestError("source 不可為空")
    if not symbol:
        raise BadRequestError("symbol 不可為空")
    if market not in _VALID_MARKETS:
        raise BadRequestError(f"market '{market}' 不合法(可用:us / crypto / tw)")
    if direction not in _VALID_DIRECTIONS:
        raise BadRequestError(f"direction '{direction}' 不合法(可用:long / short)")
    if not _is_iso_date(entry_date):
        raise BadRequestError(f"entry_date '{item.get('entry_date')}' 格式須為 YYYY-MM-DD")

    return {
        "source": source,
        "symbol": symbol,
        "market": market,
        "direction": direction,
        "entry_date": entry_date,
        "entry_price": item.get("entry_price"),
        "confirm": item.get("confirm"),
        "invalid": item.get("invalid"),
        "target": item.get("target"),
        "note": item.get("note"),
    }


def import_positions(items: list[dict]) -> dict:
    """Validate and insert positions; returns {"imported": n, "skipped": m}."""
    cleaned: list[dict] = []
    for i, item in enumerate(items, start=1):
        try:
            cleaned.append(_clean(item))
        except BadRequestError as e:
            raise BadRequestError(f"第 {i} 筆:{e.message}") from e

    imported, skipped = portfolio_repository.bulk_insert(cleaned)
    return {"imported": imported, "skipped": skipped}


def add_position(item: dict) -> dict:
    """Add one position from the UI and return it.

    Stricter than an import, because a typo is easy to make by hand: the date
    can't be in the future and the levels must sit on the right sides of the
    entry. The market is guessed from the ticker when omitted.
    """
    symbol = (item.get("symbol") or "").strip().upper()
    market = item.get("market") or market_service.guess_market(symbol)
    position = _clean({**item, "symbol": symbol, "market": market})
    if position["entry_date"] > date.today().isoformat():
        raise BadRequestError("進場日不能是未來的日期")
    _check_levels(position)
    return _position_out(portfolio_repository.get(portfolio_repository.insert(position)))


def _check_levels(position: dict) -> None:
    """Stop, entry and target must be in this order for a long, reversed for a short."""
    names = {"invalid": "停損價", "entry_price": "進場價", "target": "停利價"}
    levels = [(names[key], position[key]) for key in names if position[key] is not None]
    is_long = position["direction"] == "long"
    if not is_long:
        levels.reverse()
    for (lower_name, lower), (upper_name, upper) in zip(levels, levels[1:]):
        if lower >= upper:
            side = "做多" if is_long else "做空"
            raise BadRequestError(f"{side}時{lower_name}({lower:g})必須低於{upper_name}({upper:g})")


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


def _fetch_bars(
    provider: Provider, open_positions: list[dict], earliest: str
) -> dict[str, dict[str, list[dict] | None]]:
    """Fetch the open positions' daily bars grouped by market; SPY rides along with the us batch.

    period_days covers back to `earliest`, the first entry_date needed (+10
    days slack); a whole-group fetch failure is logged and treated as "no
    data" so the other markets still refresh.
    """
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


def _touches(bar: dict, level: float | None, upward: bool) -> bool:
    """Whether the bar traded at `level` or beyond it, moving up (or down)."""
    extreme = bar["high"] if upward else bar["low"]
    if level is None or extreme is None:
        return False
    return extreme >= level if upward else extreme <= level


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

    is_long = pos["direction"] == "long"
    confirm_touched = bool(pos["confirm_touched"])
    exit_bar: dict | None = None
    for bar in window:
        # Mark the confirm touch before the exit checks so a day touching both
        # is recorded as touched yet still exits.
        if _touches(bar, pos["confirm"], upward=is_long):
            confirm_touched = True
        # Exits only count strictly AFTER the entry day (entry is at its close).
        if bar["date"] <= entry_date:
            continue
        if _touches(bar, pos["invalid"], upward=not is_long):  # before the target: conservative
            exit_bar = bar
            fields.update(status="stopped", exit_price=pos["invalid"], exit_reason="invalid")
            break
        if _touches(bar, pos["target"], upward=is_long):
            exit_bar = bar
            fields.update(status="closed", exit_price=pos["target"], exit_reason="target")
            break
    fields["confirm_touched"] = 1 if confirm_touched else 0

    if exit_bar is not None:
        # The position's window ends at the exit day; freeze last_* there.
        fields.update(
            exit_date=exit_bar["date"], last_price=exit_bar["close"], last_date=exit_bar["date"]
        )
        spy_end = _spy_close_on_or_before(spy_bars, exit_bar["date"])
    else:
        last_bar = window[-1]
        fields.update(last_price=last_bar["close"], last_date=last_bar["date"])
        spy_end = spy_bars[-1]["close"] if spy_bars else None

    # spy_exit = SPY close at the window end (frozen at exit_date after the exit).
    if spy_end is not None:
        fields["spy_exit"] = spy_end
    fields.update(_missing_spy_entry(pos, entry_date, spy_bars))
    return fields


def _missing_spy_entry(pos: dict, entry_date: str, spy_bars: list[dict]) -> dict:
    if pos["spy_entry"] is not None:
        return {}
    spy_entry = _spy_close_on_or_after(spy_bars, entry_date)
    return {} if spy_entry is None else {"spy_entry": spy_entry}


def _settle_benchmark(pos: dict, spy_bars: list[dict]) -> dict:
    """The SPY window of a position closed by hand (its exit wasn't found by a replay)."""
    spy_exit = _spy_close_on_or_before(spy_bars, pos["exit_date"])
    if spy_exit is None:
        return {}
    return {"spy_exit": spy_exit, **_missing_spy_entry(pos, pos["entry_date"], spy_bars)}


def refresh() -> dict:
    """Fetch the latest bars, settle exits, update market values.

    Returns the snapshot plus the held symbols no prices were found for.
    """
    missing: set[str] = set()
    positions = portfolio_repository.list_all()
    open_positions = [p for p in positions if p["status"] == "open"]
    no_benchmark = [p for p in positions if p["status"] != "open" and p["spy_exit"] is None]

    if open_positions or no_benchmark:
        provider = _resolve_provider()
        earliest = min(p["entry_date"] for p in open_positions + no_benchmark)
        bars_by_market = _fetch_bars(provider, open_positions, earliest)
        spy_bars = bars_by_market.get("us", {}).get(_SPY) or []
        for pos in no_benchmark:
            portfolio_repository.update_market_state(pos["id"], **_settle_benchmark(pos, spy_bars))
        for pos in open_positions:
            sym_bars = bars_by_market.get(pos["market"], {}).get(pos["symbol"])
            if not sym_bars:
                missing.add(pos["symbol"])
            fields = _replay_position(pos, sym_bars, spy_bars)
            if fields:
                portfolio_repository.update_market_state(pos["id"], **fields)

    portfolio_repository.set_meta(
        _REFRESHED_AT_KEY, datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    return {**snapshot(), "missing_symbols": sorted(missing)}


# ---------------------------------------------------------------------------
# Close by hand
# ---------------------------------------------------------------------------

def close_position(position_id: int, exit_price: float, exit_date: str) -> dict:
    """Close an open position at the given price and date; returns it."""
    pos = portfolio_repository.get(position_id)
    if pos is None:
        raise NotFoundError("找不到該部位")
    if pos["status"] != "open":
        raise BadRequestError("這個部位已經出場了")
    if pos["entry_price"] is None:
        raise BadRequestError("這個部位還沒有進場價,請先更新行情再平倉")
    if not _is_iso_date(exit_date):
        raise BadRequestError(f"出場日 '{exit_date}' 格式須為 YYYY-MM-DD")
    if not pos["entry_date"] <= exit_date <= date.today().isoformat():
        raise BadRequestError("出場日不能早於進場日,也不能是未來的日期")

    portfolio_repository.update_market_state(
        position_id,
        status="closed",
        exit_reason="manual",
        exit_price=exit_price,
        exit_date=exit_date,
        last_price=exit_price,
        last_date=exit_date,
        spy_exit=None,  # the next refresh() fills in SPY's close at exit_date
    )
    return _position_out(portfolio_repository.get(position_id))


# ---------------------------------------------------------------------------
# Snapshot (GET payload, incl. summary)
# ---------------------------------------------------------------------------

def _return_pct(row: dict) -> float | None:
    """Percent return, to exit_price after the exit and to last_price while open."""
    entry = row["entry_price"]
    if not entry:  # None (not refreshed yet) or 0 (guards division)
        return None
    end = row["last_price"] if row["status"] == "open" else row["exit_price"]
    if end is None:
        return None
    side = 1 if row["direction"] == "long" else -1
    return (end / entry - 1) * side * 100


def _spy_return_pct(row: dict) -> float | None:
    """SPY return over the same window (spy_exit is frozen after the exit)."""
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
        "closed": sum(1 for row in rows if row["status"] == "closed"),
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
        "direction": row["direction"],
        "entry_date": row["entry_date"],
        "entry_price": row["entry_price"],
        "confirm": row["confirm"],
        "invalid": row["invalid"],
        "target": row["target"],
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
