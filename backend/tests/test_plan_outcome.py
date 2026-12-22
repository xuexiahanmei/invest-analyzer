"""Plan scorecard tests: the replay rules (fills, stop-first, scale-out,
expiry, gaps) on hand-made bars, and the refresh / scorecard API on a temp
database with a fake data source.

No network: the provider is a fake serving canned DataFrames.
"""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.models.trade_plan import PlanOutcome
from app.repositories import trade_plan_repository
from app.schemas.response import TradePlan
from app.services import plan_outcome_service, providers
from app.services.plan_outcome_service import LIMIT_EXPIRY_BARS, Bar, replay

AS_OF = "2026-03-01"


def _plan(**overrides) -> TradePlan:
    """Long at market: risk 5 (100 -> 95), targets at 2R and 4R."""
    fields = {
        "direction": "bullish",
        "entry_type": "market",
        "confidence": "medium",
        "entry": 100.0,
        "stop_loss": 95.0,
        "take_profit_1": 110.0,
        "take_profit_2": 120.0,
        "key_levels": [],
        "reasons": ["測試"],
        "invalidation": "跌破 95",
        "summary": "測試計畫",
    }
    fields.update(overrides)
    return TradePlan(**fields)


def _bars(*ohlc: tuple[float, float, float, float]) -> list[Bar]:
    """Daily bars starting the day after AS_OF."""
    days = pd.date_range("2026-03-02", periods=len(ohlc), freq="D")
    return [Bar(f"{d:%Y-%m-%d}", *row) for d, row in zip(days, ohlc)]


# ---------------------------------------------------------------------------
# replay: exits
# ---------------------------------------------------------------------------

def test_two_targets_scale_out_half_at_each():
    out = replay(_plan(), 100.0, AS_OF, _bars((101, 111, 100, 110), (110, 121, 109, 120)))
    assert out.status == "closed" and out.exit_reason == "target"
    assert out.tp1_hit is True
    assert (out.filled_at, out.fill_price) == (AS_OF, 100.0)
    assert (out.exit_at, out.exit_price) == ("2026-03-03", 120.0)
    assert out.r_multiple == 3.0  # half at 2R + half at 4R


def test_after_first_target_the_rest_exits_at_breakeven():
    out = replay(_plan(), 100.0, AS_OF, _bars((101, 111, 100, 110), (105, 106, 99, 100)))
    assert out.exit_reason == "breakeven" and out.exit_price == 100.0
    assert out.r_multiple == 1.0  # half at 2R + half at 0R


def test_stop_before_any_target_loses_one_r():
    out = replay(_plan(), 100.0, AS_OF, _bars((99, 101, 94, 96)))
    assert (out.status, out.exit_reason, out.exit_price, out.r_multiple) == ("closed", "stop", 95.0, -1.0)


def test_gap_through_the_stop_exits_at_the_open():
    out = replay(_plan(), 100.0, AS_OF, _bars((90, 92, 89, 91)))
    assert out.exit_price == 90.0 and out.r_multiple == -2.0


def test_bar_reaching_stop_and_target_counts_as_stopped():
    out = replay(_plan(), 100.0, AS_OF, _bars((100, 111, 94, 105)))
    assert out.exit_reason == "stop" and out.r_multiple == -1.0


def test_single_target_exits_the_whole_short_position():
    plan = _plan(direction="bearish", stop_loss=105.0, take_profit_1=90.0, take_profit_2=None)
    out = replay(plan, 100.0, AS_OF, _bars((99, 100, 89, 90)))
    assert (out.exit_reason, out.tp1_hit, out.r_multiple) == ("target", False, 2.0)


def test_targets_are_taken_nearest_first():
    out = replay(_plan(take_profit_1=120.0, take_profit_2=110.0), 100.0, AS_OF, _bars((101, 111, 100, 110)))
    assert out.status == "open" and out.tp1_hit is True


# ---------------------------------------------------------------------------
# replay: entries and open positions
# ---------------------------------------------------------------------------

def test_market_entry_uses_the_close_the_ai_saw():
    # The plan says 100, but the AI saw 101: the risk is 6, not 5.
    out = replay(_plan(), 101.0, AS_OF, _bars((101, 104, 98, 98)))
    assert out.fill_price == 101.0
    assert out.r_multiple == -0.5  # marked to the last close (98)


def test_market_plan_without_later_bars_is_open_at_zero():
    out = replay(_plan(), 100.0, AS_OF, [])
    assert (out.status, out.r_multiple, out.last_bar) == ("open", 0.0, None)


def test_limit_fills_on_touch_and_targets_wait_for_the_next_bar():
    plan = _plan(entry_type="limit", entry=95.0, stop_loss=90.0, take_profit_1=105.0, take_profit_2=None)
    bars = _bars((99, 106, 94, 104), (104, 106, 103, 105))
    out = replay(plan, 100.0, AS_OF, bars[:1])
    assert (out.status, out.filled_at, out.fill_price) == ("open", "2026-03-02", 95.0)

    out = replay(plan, 100.0, AS_OF, bars)
    assert (out.status, out.exit_at, out.r_multiple) == ("closed", "2026-03-03", 2.0)


def test_limit_fill_bar_can_still_stop_out():
    plan = _plan(entry_type="limit", entry=95.0, stop_loss=90.0, take_profit_1=105.0, take_profit_2=None)
    out = replay(plan, 100.0, AS_OF, _bars((99, 99, 89, 90)))
    assert (out.filled_at, out.exit_reason, out.r_multiple) == ("2026-03-02", "stop", -1.0)


def test_limit_above_the_close_waits_for_the_high():
    plan = _plan(entry_type="limit", entry=105.0, stop_loss=100.0, take_profit_1=115.0, take_profit_2=None)
    out = replay(plan, 100.0, AS_OF, _bars((101, 104, 100.5, 103)))
    assert out.status == "pending" and out.r_multiple is None
    out = replay(plan, 100.0, AS_OF, _bars((101, 104, 100.5, 103), (104, 106, 103, 105)))
    assert (out.status, out.filled_at, out.r_multiple) == ("open", "2026-03-03", 0.0)


def test_unfilled_limit_expires_after_the_limit():
    plan = _plan(entry_type="limit", entry=95.0, stop_loss=90.0)
    quiet = [(100, 101, 99, 100)] * LIMIT_EXPIRY_BARS
    assert replay(plan, 100.0, AS_OF, _bars(*quiet[:-1])).status == "pending"
    out = replay(plan, 100.0, AS_OF, _bars(*quiet))
    assert out.status == "expired" and out.filled_at is None


# ---------------------------------------------------------------------------
# replay: plans that are not trades
# ---------------------------------------------------------------------------

def test_neutral_plan_is_not_a_trade():
    plan = _plan(direction="neutral", entry_type="none", entry=None, stop_loss=None,
                 take_profit_1=None, take_profit_2=None)
    assert replay(plan, 100.0, AS_OF, []).status == "neutral"


@pytest.mark.parametrize(
    "overrides",
    [
        {"stop_loss": 105.0},  # stop above a long entry
        {"take_profit_1": 90.0, "take_profit_2": None},  # no target on the profit side
    ],
)
def test_wrong_side_prices_make_the_plan_invalid(overrides):
    assert replay(_plan(**overrides), 100.0, AS_OF, []).status == "invalid"


def test_market_entry_past_the_stop_is_invalid():
    # The AI saw 94, already below its own stop.
    assert replay(_plan(), 94.0, AS_OF, []).status == "invalid"


# ---------------------------------------------------------------------------
# API: refresh + scorecard
# ---------------------------------------------------------------------------

class FakeProvider:
    name = "yfinance"
    label = "Fake"
    supported_markets = {"us", "crypto", "tw"}
    supported_intervals = {"1d"}

    def __init__(self, frames: dict):
        self.frames = frames
        self.calls: list[str] = []

    def is_ready(self) -> bool:
        return True

    def fetch_all(self, market, symbols, period_days, interval):
        self.calls.extend(symbols)
        return {sym: self.frames.get(sym) for sym in symbols}


def _frame(*ohlc: tuple[float, float, float, float]) -> pd.DataFrame:
    """Daily bars from AS_OF itself (which the replay must skip) onward."""
    index = pd.date_range(AS_OF, periods=len(ohlc), freq="D")
    return pd.DataFrame(ohlc, columns=["Open", "High", "Low", "Close"], index=index)


@pytest.fixture
def fake_provider(monkeypatch):
    fake = FakeProvider({
        # AS_OF bar would stop the plan out if it were replayed by mistake.
        "WIN": _frame((100, 100, 80, 100), (101, 111, 100, 110), (110, 121, 109, 120)),
        "LOSS": _frame((100, 100, 100, 100), (99, 101, 94, 96)),
        "FLAT": _frame((100, 100, 100, 100), (100, 103, 99, 102)),
    })
    monkeypatch.setitem(providers.PROVIDERS, "yfinance", fake)
    return fake


@pytest.fixture
def client(tmp_path, monkeypatch, fake_provider):
    db_path = tmp_path / "plans.db"
    monkeypatch.setattr(trade_plan_repository, "get_settings", lambda: Settings(db_path=str(db_path)))
    trade_plan_repository.init_db()
    return TestClient(app)


def _add_plan(symbol: str, plan: TradePlan, strategy: str = "trend_following", model: str = "haiku",
              data_source: str = "yfinance") -> int:
    plan_id = trade_plan_repository.create_running(
        symbol=symbol, market="us", interval="1d", strategy=strategy, model=model, data_source=data_source,
    )
    trade_plan_repository.finish(
        plan_id, direction=plan.direction, plan_json=plan.model_dump_json(),
        last_close=100.0, as_of=AS_OF, cost_usd=None,
    )
    return plan_id


def _neutral() -> TradePlan:
    return _plan(direction="neutral", entry_type="none", entry=None, stop_loss=None,
                 take_profit_1=None, take_profit_2=None)


def test_refresh_scores_each_strategy_and_model(client):
    _add_plan("WIN", _plan())
    _add_plan("WIN", _neutral())
    _add_plan("LOSS", _plan(), strategy="mean_reversion", model="sonnet")
    _add_plan("FLAT", _plan(), strategy="mean_reversion", model="sonnet")

    before = client.get("/api/trade-plans/scorecard").json()["data"]
    assert before["overall"]["unevaluated"] == 4 and before["refreshed_at"] is None

    resp = client.post("/api/trade-plans/scorecard/refresh")
    assert resp.status_code == 200
    card = resp.json()["data"]

    overall = card["overall"]
    assert (overall["plans"], overall["unevaluated"], overall["neutral"]) == (4, 0, 1)
    assert (overall["open"], overall["closed"]) == (1, 2)
    assert overall["win_rate_pct"] == 50.0
    assert overall["avg_r"] == 1.0  # (+3R - 1R) / 2
    assert overall["total_r"] == 2.0
    assert card["refreshed_at"] is not None and card["fetch_failures"] == []

    groups = {(g["strategy"], g["model"]): g for g in card["groups"]}
    assert groups[("trend_following", "haiku")]["avg_r"] == 3.0
    assert groups[("trend_following", "haiku")]["neutral"] == 1
    mean_rev = groups[("mean_reversion", "sonnet")]
    assert (mean_rev["closed"], mean_rev["open"], mean_rev["avg_r"]) == (1, 1, -1.0)


def test_settled_plans_are_not_fetched_again(client, fake_provider):
    _add_plan("WIN", _plan())
    _add_plan("FLAT", _plan())
    _add_plan("WIN", _neutral())  # needs no prices at all

    client.post("/api/trade-plans/scorecard/refresh")
    assert sorted(fake_provider.calls) == ["FLAT", "WIN"]

    fake_provider.calls.clear()
    client.post("/api/trade-plans/scorecard/refresh")
    assert fake_provider.calls == ["FLAT"]  # only the open trade is replayed again


def test_plan_detail_and_history_show_the_outcome(client):
    plan_id = _add_plan("WIN", _plan())
    assert client.get(f"/api/trade-plans/{plan_id}").json()["data"]["outcome"] is None

    client.post("/api/trade-plans/scorecard/refresh")

    outcome = client.get(f"/api/trade-plans/{plan_id}").json()["data"]["outcome"]
    assert outcome["status"] == "closed" and outcome["exit_reason"] == "target"
    assert outcome["r_multiple"] == 3.0 and outcome["tp1_hit"] is True
    item = client.get("/api/trade-plans").json()["data"][0]
    assert (item["outcome"], item["r_multiple"]) == ("closed", 3.0)


def test_refresh_time_moves_even_when_every_plan_is_settled(client):
    _add_plan("WIN", _plan())
    client.post("/api/trade-plans/scorecard/refresh")
    trade_plan_repository.set_meta("scorecard_refreshed_at", "2026-01-01T00:00:00+00:00")

    card = client.post("/api/trade-plans/scorecard/refresh").json()["data"]
    assert card["refreshed_at"] > "2026-01-01T00:00:00+00:00"
    assert client.get("/api/trade-plans/scorecard").json()["data"]["refreshed_at"] == card["refreshed_at"]


def test_plans_without_bars_are_reported_and_stay_unevaluated(client, fake_provider):
    gone = [_add_plan("GONE", _plan()), _add_plan("GONE", _plan())]
    unknown_source = _add_plan("WIN", _plan(), data_source="nope")
    _add_plan("WIN", _plan())

    card = client.post("/api/trade-plans/scorecard/refresh").json()["data"]
    assert (card["overall"]["unevaluated"], card["overall"]["closed"]) == (3, 1)
    failures = {f["plan_id"]: f for f in card["fetch_failures"]}
    assert sorted(failures) == [*gone, unknown_source]
    assert failures[gone[0]]["symbol"] == "GONE" and "抓不到 GONE" in failures[gone[0]]["reason"]
    assert "nope" in failures[unknown_source]["reason"]
    assert fake_provider.calls.count("GONE") == 1  # a failed series is not fetched twice


def test_failed_fetch_keeps_the_previous_outcome(client, fake_provider):
    plan_id = _add_plan("FLAT", _plan())
    client.post("/api/trade-plans/scorecard/refresh")

    fake_provider.frames.pop("FLAT")
    card = client.post("/api/trade-plans/scorecard/refresh").json()["data"]
    assert card["overall"]["open"] == 1
    assert [f["plan_id"] for f in card["fetch_failures"]] == [plan_id]


def test_scorecard_with_no_plans(client):
    card = client.get("/api/trade-plans/scorecard").json()["data"]
    assert card["overall"]["plans"] == 0 and card["overall"]["avg_r"] is None
    assert card["groups"] == []


def test_win_rate_keeps_two_decimals():
    outcomes = [PlanOutcome(status="closed", r_multiple=r) for r in (1.0, 2.0, -1.0)]
    assert plan_outcome_service._stats(outcomes)["win_rate_pct"] == 66.67


def test_stats_count_missing_outcomes_as_unevaluated():
    stats = plan_outcome_service._stats([None])
    assert stats["unevaluated"] == 1 and stats["win_rate_pct"] is None
