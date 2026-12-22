"""Plan scorecard: replay the bars that came after each AI trade plan to see
what actually happened, then score every strategy x model pair in R
multiples (1R = the plan's own risk, entry to stop).

Simulation rules, conservative wherever a bar is ambiguous:

- Entry. A market plan fills at the close the AI saw (last_close). A limit
  plan waits for a later bar to reach its entry: an entry below last_close
  fills when the low gets there, one above it when the high does. A limit
  order still unfilled after LIMIT_EXPIRY_BARS bars expires.
- Only bars strictly after the plan's as_of bar are replayed, on the plan's
  own timeframe.
- Stop first. A bar that reaches both the stop and a target counts as
  stopped, and the bar a limit order fills on can stop out but cannot reach
  a target. A bar that gaps through the stop exits at its open; targets
  exit at their own price.
- Two targets scale out: half the position exits at the nearer target, the
  stop moves to the entry (breakeven) and the rest rides to the further
  target. With one valid target the whole position exits there.
- A neutral plan has nothing to replay, and a plan whose stop or targets sit
  on the wrong side of its entry is 'invalid'; neither counts as a trade.

closed / expired / neutral / invalid outcomes are final. pending and open
plans are replayed from scratch on every refresh, so an unfinished last bar
corrects itself next time.
"""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import NamedTuple

import pandas as pd

from app.exceptions import AppError
from app.models.trade_plan import PlanOutcome, TradePlanRecord
from app.repositories import trade_plan_repository
from app.schemas.response import TradePlan
from app.services import analysis_service, chart_service

log = logging.getLogger("invest.plan_outcome_service")

LIMIT_EXPIRY_BARS = 20
FINAL_STATUSES = frozenset({"closed", "expired", "neutral", "invalid"})

# Extra days fetched before the plan's as_of date, so the first later bar is covered.
_PERIOD_SLACK_DAYS = 5

_REFRESHED_AT_KEY = "scorecard_refreshed_at"


class Bar(NamedTuple):
    label: str  # chart_service.bar_label, comparable with the plan's as_of
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Trade:
    """The trade a plan describes, with the entry it would really get."""

    side: int  # +1 long, -1 short: "(price - entry) * side" is profit
    entry: float
    stop: float
    targets: tuple[float, ...]  # valid targets, nearest first (one or two)

    @property
    def risk(self) -> float:
        """Entry-to-stop distance (1R); trade_from_plan guarantees it is positive."""
        return (self.entry - self.stop) * self.side

    def r(self, price: float) -> float:
        """Profit at `price` in units of the initial risk."""
        return (price - self.entry) * self.side / self.risk

    def reached_stop(self, bar: Bar, stop: float) -> bool:
        adverse = bar.low if self.side == 1 else bar.high
        return (adverse - stop) * self.side <= 0

    def reached_target(self, bar: Bar, target: float) -> bool:
        favorable = bar.high if self.side == 1 else bar.low
        return (favorable - target) * self.side >= 0

    def stop_fill(self, bar: Bar, stop: float) -> float:
        """The stop's price, or the open when the bar gapped through it."""
        return bar.open if (bar.open - stop) * self.side < 0 else stop


def trade_from_plan(plan: TradePlan, last_close: float | None) -> Trade | None:
    """The plan as a trade, or None when there is nothing valid to replay."""
    if plan.direction == "neutral" or plan.stop_loss is None:
        return None
    side = 1 if plan.direction == "bullish" else -1
    entry = last_close if plan.entry_type == "market" else plan.entry
    if entry is None or (entry - plan.stop_loss) * side <= 0:
        return None
    targets = sorted(
        {t for t in (plan.take_profit_1, plan.take_profit_2) if t is not None and (t - entry) * side > 0},
        key=lambda t: (t - entry) * side,
    )
    if not targets:
        return None
    return Trade(side=side, entry=entry, stop=plan.stop_loss, targets=tuple(targets))


def replay(plan: TradePlan, last_close: float | None, as_of: str | None, bars: list[Bar]) -> PlanOutcome:
    """Walk the bars after the plan and report how it played out (see the module rules)."""
    if plan.direction == "neutral":
        return PlanOutcome(status="neutral")
    trade = trade_from_plan(plan, last_close)
    if trade is None:
        return PlanOutcome(status="invalid")

    out = PlanOutcome(status="pending")
    if plan.entry_type == "market":
        out.status, out.filled_at, out.fill_price = "open", as_of, trade.entry
    entry_below_close = last_close is None or trade.entry <= last_close

    stop = trade.stop
    remaining = 1.0  # share of the position still held
    realized = 0.0  # R already banked by partial exits
    for waited, bar in enumerate(bars, start=1):
        out.last_bar = bar.label
        filled_on_this_bar = False
        if out.status == "pending":
            touched = bar.low <= trade.entry if entry_below_close else bar.high >= trade.entry
            if not touched:
                if waited >= LIMIT_EXPIRY_BARS:
                    out.status = "expired"
                    return out
                continue
            out.status, out.filled_at, out.fill_price = "open", bar.label, trade.entry
            filled_on_this_bar = True

        if trade.reached_stop(bar, stop):
            exit_price = trade.stop_fill(bar, stop)
            realized += remaining * trade.r(exit_price)
            return _closed(out, bar, exit_price, "breakeven" if out.tp1_hit else "stop", realized)
        if filled_on_this_bar:
            continue

        target = trade.targets[1] if out.tp1_hit else trade.targets[0]
        if not trade.reached_target(bar, target):
            continue
        if out.tp1_hit or len(trade.targets) == 1:
            realized += remaining * trade.r(target)
            return _closed(out, bar, target, "target", realized)
        # Scale out: bank half at the nearer target, protect the rest at breakeven.
        realized += 0.5 * trade.r(target)
        remaining = 0.5
        out.tp1_hit = True
        stop = trade.entry

    if out.status == "open":
        mark = bars[-1].close if bars else trade.entry
        out.r_multiple = round(realized + remaining * trade.r(mark), 2)
    return out


def _closed(out: PlanOutcome, bar: Bar, price: float, reason: str, realized: float) -> PlanOutcome:
    out.status, out.exit_at, out.exit_price, out.exit_reason = "closed", bar.label, price, reason
    out.r_multiple = round(realized, 2)
    return out


# ---------------------------------------------------------------------------
# Refresh: fetch the bars after each unsettled plan and store its outcome
# ---------------------------------------------------------------------------

class FetchResult(NamedTuple):
    """One series' bars, or the reason they could not be fetched."""

    df: pd.DataFrame | None
    error: str = ""


def refresh() -> dict:
    """Replay every plan without a final outcome, store the results, return the scorecard.

    A plan whose bars can't be fetched right now (source not ready, network
    error) keeps its previous outcome, is reported in fetch_failures, and is
    retried on the next refresh.
    """
    known = trade_plan_repository.outcomes_by_plan()
    bar_cache: dict[tuple, FetchResult] = {}
    failures: list[dict] = []
    for record in trade_plan_repository.list_succeeded():  # oldest first: widest fetch per series
        previous = known.get(record.id)
        if previous is not None and previous.status in FINAL_STATUSES:
            continue
        plan = TradePlan.model_validate_json(record.plan_json)
        bars: list[Bar] = []
        if trade_from_plan(plan, record.last_close) is not None:  # only real trades need prices
            fetched = _cached_bars(record, bar_cache)
            if fetched.df is None:
                failures.append({"plan_id": record.id, "symbol": record.symbol, "reason": fetched.error})
                continue
            bars = _bars_after(fetched.df, record.interval, record.as_of)
        outcome = replay(plan, record.last_close, record.as_of, bars)
        trade_plan_repository.save_outcome(record.id, outcome)
    # Stamped on every refresh: settled plans are skipped, so their evaluated_at can't tell.
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    trade_plan_repository.set_meta(_REFRESHED_AT_KEY, now)
    return {**scorecard(), "fetch_failures": failures}


def _cached_bars(record: TradePlanRecord, cache: dict[tuple, FetchResult]) -> FetchResult:
    """One fetch per (source, market, timeframe, symbol) for the whole refresh."""
    key = (record.data_source, record.market, record.interval, record.symbol)
    if key not in cache:
        cache[key] = _fetch_bars(record)
    return cache[key]


def _fetch_bars(record: TradePlanRecord) -> FetchResult:
    days = (date.today() - date.fromisoformat(record.as_of[:10])).days + _PERIOD_SLACK_DAYS
    try:
        provider = analysis_service.resolve_provider(record.data_source, record.market, record.interval)
        return FetchResult(chart_service.load_bars(
            record.symbol, record.market, record.interval, provider, period_days=max(days, _PERIOD_SLACK_DAYS)
        ))
    except AppError as e:  # already carries a readable message
        log.warning("Plan %s: fetching %s failed: %s", record.id, record.symbol, e)
        return FetchResult(None, e.message)
    except Exception:  # noqa: BLE001 -- one series must not sink the whole refresh
        log.exception("Plan %s: fetching %s failed", record.id, record.symbol)
        return FetchResult(None, "抓取 K 線時發生非預期的錯誤,詳情見後端 log")


def _bars_after(df: pd.DataFrame, interval: str, as_of: str) -> list[Bar]:
    bars: list[Bar] = []
    for ts, o, h, lo, c in zip(df.index, df["Open"], df["High"], df["Low"], df["Close"]):
        label = chart_service.bar_label(ts, interval)
        if label > as_of:  # same format as as_of, so string order is time order
            bars.append(Bar(label, float(o), float(h), float(lo), float(c)))
    return bars


# ---------------------------------------------------------------------------
# Scorecard: stats per strategy x model
# ---------------------------------------------------------------------------

def scorecard() -> dict:
    """The GET /api/trade-plans/scorecard payload (matches schemas.response.PlanScorecard)."""
    records = trade_plan_repository.list_succeeded()
    outcomes = trade_plan_repository.outcomes_by_plan()

    groups: dict[tuple[str, str], list[PlanOutcome | None]] = {}
    for record in records:
        groups.setdefault((record.strategy, record.model), []).append(outcomes.get(record.id))

    return {
        "overall": _stats([outcomes.get(r.id) for r in records]),
        "groups": [
            {"strategy": strategy, "model": model, **_stats(items)}
            for (strategy, model), items in sorted(groups.items())
        ],
        "refreshed_at": trade_plan_repository.get_meta(_REFRESHED_AT_KEY),
    }


def _stats(items: list[PlanOutcome | None]) -> dict:
    counts = Counter(o.status if o else "unevaluated" for o in items)
    closed_r = [o.r_multiple for o in items if o and o.status == "closed" and o.r_multiple is not None]
    return {
        "plans": len(items),
        "unevaluated": counts["unevaluated"],
        "neutral": counts["neutral"],
        "invalid": counts["invalid"],
        "not_filled": counts["pending"] + counts["expired"],
        "open": counts["open"],
        "closed": len(closed_r),
        "win_rate_pct": round(sum(r > 0 for r in closed_r) / len(closed_r) * 100, 2) if closed_r else None,
        "avg_r": round(sum(closed_r) / len(closed_r), 2) if closed_r else None,
        "total_r": round(sum(closed_r), 2) if closed_r else None,
    }
