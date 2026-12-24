"""Trade plan + chart tests: metrics math, bar cleaning / chart times, the new
indicators, and the API flow (validate -> 202 running -> poll -> succeeded /
failed).

No network and no claude CLI: providers are replaced by a fake that serves a
canned DataFrame, and ai_service.analyze is monkeypatched.
"""
from __future__ import annotations

import time
from typing import get_args

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.exceptions import BadRequestError
from app.main import app
from app.repositories import trade_plan_repository
from app.schemas.request import AnalysisInterval, Timeframe
from app.schemas.response import TradePlan
from app.services import chart_service, indicators, providers, timeframes, trade_plan_service


def _plan(**overrides) -> TradePlan:
    """The short setup from the reference screenshot (BTC, bearish, enter at market)."""
    fields = {
        "direction": "bearish",
        "entry_type": "market",
        "confidence": "medium",
        "entry": 42118.88,
        "stop_loss": 50021.52,
        "take_profit_1": 34216.24,
        "take_profit_2": 28000.00,
        "key_levels": [{"price": 52000.0, "label": "跌破的前低", "kind": "resistance"}],
        "reasons": ["價格跌破前低", "賣量放大", "RSI 超賣但趨勢向下"],
        "invalidation": "收復 50,000 以上",
        "summary": "空頭結構,反彈至壓力前偏空看待",
    }
    fields.update(overrides)
    return TradePlan(**fields)


# ---------------------------------------------------------------------------
# compute_metrics: risk % and reward:risk come from code, not the model
# ---------------------------------------------------------------------------

def test_metrics_match_reference_short_setup():
    m = trade_plan_service.compute_metrics(_plan(), last_close=41980.99)
    assert m.risk_pct == 18.76
    assert m.reward_risk == 1.79  # measured to TP2, the furthest target
    assert m.reward_risk_tp1 == 1.0
    assert m.warnings == []


def test_metrics_long_setup():
    plan = _plan(direction="bullish", entry=100, stop_loss=95, take_profit_1=110, take_profit_2=None)
    m = trade_plan_service.compute_metrics(plan, last_close=100)
    assert m.risk_pct == 5.0
    assert m.reward_risk == 2.0
    assert m.reward_risk_tp1 == 2.0


def test_metrics_stop_on_wrong_side_yields_no_numbers():
    plan = _plan(direction="bullish", entry=100, stop_loss=105, take_profit_1=110, take_profit_2=None)
    m = trade_plan_service.compute_metrics(plan, last_close=100)
    assert m.risk_pct is None and m.reward_risk is None
    assert "停損價應低於進場價" in m.warnings[0]


def test_metrics_skip_target_on_wrong_side():
    plan = _plan(direction="bullish", entry=100, stop_loss=95, take_profit_1=90, take_profit_2=115)
    m = trade_plan_service.compute_metrics(plan, last_close=100)
    assert m.reward_risk == 3.0
    assert m.reward_risk_tp1 is None
    assert any("停利 1 應高於進場價" in w for w in m.warnings)


def test_metrics_flag_low_reward_risk_and_far_market_entry():
    plan = _plan(direction="bullish", entry=110, stop_loss=100, take_profit_1=115, take_profit_2=None)
    m = trade_plan_service.compute_metrics(plan, last_close=100)
    assert any("低於 1:1" in w for w in m.warnings)
    assert any("市價進場價" in w for w in m.warnings)


def test_metrics_limit_entry_may_be_away_from_last_close():
    plan = _plan(direction="bullish", entry_type="limit", entry=90, stop_loss=85, take_profit_1=100, take_profit_2=None)
    m = trade_plan_service.compute_metrics(plan, last_close=100)
    assert m.warnings == []


def test_metrics_neutral_plan_has_no_numbers():
    plan = _plan(
        direction="neutral", entry_type="none",
        entry=None, stop_loss=None, take_profit_1=None, take_profit_2=None,
    )
    m = trade_plan_service.compute_metrics(plan, last_close=100)
    assert m.risk_pct is None and m.reward_risk is None and m.warnings == []


def test_plan_schema_requires_every_field_and_forbids_extras():
    schema = trade_plan_service.PLAN_SCHEMA
    assert set(schema["required"]) == set(TradePlan.model_fields)
    assert schema["additionalProperties"] is False


# ---------------------------------------------------------------------------
# chart_service: cleaning, exchange-local times, market guess
# ---------------------------------------------------------------------------

def test_every_timeframe_has_a_lookback_and_a_label():
    assert set(get_args(AnalysisInterval)) == set(timeframes.LOOKBACK_DAYS) == set(timeframes.LABELS)
    assert set(get_args(Timeframe)) <= set(timeframes.LOOKBACK_DAYS)
    assert timeframes.INTRADAY <= set(timeframes.LOOKBACK_DAYS)


def test_clean_converts_intraday_to_exchange_local_time():
    index = pd.DatetimeIndex(["2026-12-09 14:30", "2026-12-09 14:45", "2026-12-09 14:45"], tz="UTC")
    raw = pd.DataFrame(
        {"Open": [1.0, None, 3.0], "Close": [1.5, 2.5, 3.5], "Volume": [10, 20, 30]}, index=index
    )
    df = chart_service._clean(raw, "us")

    # 14:30 UTC is 09:30 in New York; the duplicate bar keeps the last row.
    assert list(df.index) == [pd.Timestamp("2026-12-09 09:30"), pd.Timestamp("2026-12-09 09:45")]
    assert df["Close"].tolist() == [1.5, 3.5]
    assert (df["High"] == df["Close"]).all() and (df["Low"] == df["Close"]).all()

    bars = chart_service.bars_payload(df, "15m")
    # Unix seconds of the wall-clock time read as UTC: the chart shows 09:30.
    assert bars[0]["time"] == int(pd.Timestamp("2026-12-09 09:30", tz="UTC").timestamp())
    assert chart_service.bar_label(df.index[0], "15m") == "2026-12-09 09:30"


def test_daily_bars_use_date_strings_and_drop_bad_closes():
    raw = pd.DataFrame(
        {"Open": [10.0, 11.0, 12.0], "High": [10.5, 11.5, 12.5], "Low": [9.5, 10.5, 11.5],
         "Close": [10.2, None, 0.0]},
        index=pd.to_datetime(["2026-12-07", "2026-12-08", "2026-12-09"]),
    )
    df = chart_service._clean(raw, "tw")
    bars = chart_service.bars_payload(df, "1d")
    assert [b["time"] for b in bars] == ["2026-12-07"]
    assert bars[0]["volume"] is None


def test_resolve_market_guesses_and_rejects_unknown():
    assert chart_service.resolve_market("BTC-USD", None) == "crypto"
    assert chart_service.resolve_market("2330.TW", None) == "tw"
    assert chart_service.resolve_market("AAPL", None) == "us"
    with pytest.raises(BadRequestError):
        chart_service.resolve_market("AAPL", "forex")


# ---------------------------------------------------------------------------
# indicators added for the plan brief
# ---------------------------------------------------------------------------

def _zigzag(n: int = 80) -> pd.DataFrame:
    """Daily OHLCV that rises and falls in 20-bar waves, so swing points exist."""
    closes = [100 + (i % 20 if (i // 20) % 2 == 0 else 20 - i % 20) for i in range(n)]
    return pd.DataFrame(
        {
            "Open": closes,
            "High": [c + 1 for c in closes],
            "Low": [c - 1 for c in closes],
            "Close": [float(c) for c in closes],
            "Volume": [1_000] * (n - 1) + [3_000],
        },
        index=pd.date_range("2026-01-01", periods=n, freq="D"),
    )


def test_swings_list_confirmed_highs_and_lows_with_dates():
    lines = indicators.REGISTRY["swings"].compute(_zigzag(), _zigzag()["Close"])
    assert lines[0].startswith("- 近期轉折高點(舊→新):")
    assert lines[1].startswith("- 近期轉折低點(舊→新):")
    assert "121.00(2026-01-21)" in lines[0]  # High of the first wave's top


def test_volume_ratio_against_previous_20_bars():
    lines = indicators.REGISTRY["volume"].compute(_zigzag(), _zigzag()["Close"])
    assert lines == ["- 成交量:最新 3,000.00（為前20根均量的 3.00 倍）"]


def test_volume_without_column_reports_missing():
    df = pd.DataFrame({"Close": [1.0] * 30})
    assert "無成交量資料" in indicators.REGISTRY["volume"].compute(df, df["Close"])[0]


def test_prompt_contains_brief_and_grounding_rules():
    df = chart_service._clean(_zigzag(), "us")
    prompt = trade_plan_service.build_prompt("AAPL", "us", "1d", "fake", df)
    assert "### AAPL" in prompt
    assert "- ATR(14):" in prompt and "- 近期轉折高點" in prompt
    assert "不要使用你記憶中的任何價格" in prompt
    assert "最後一根 2026-03-21" in prompt


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

class FakeProvider:
    name = "yfinance"  # stands in for the default source
    label = "Fake"
    supported_markets = {"us", "crypto", "tw"}
    supported_intervals = {"1d", "1h"}

    def __init__(self, frames: dict):
        self.frames = frames
        self.calls: list[tuple] = []

    def is_ready(self) -> bool:
        return True

    def fetch_all(self, market, symbols, period_days, interval):
        self.calls.append((market, tuple(symbols), period_days, interval))
        return {sym: self.frames.get(sym) for sym in symbols}


@pytest.fixture
def fake_provider(monkeypatch):
    fake = FakeProvider({"AAPL": _zigzag(), "BTC-USD": _zigzag()})
    monkeypatch.setitem(providers.PROVIDERS, "yfinance", fake)
    return fake


@pytest.fixture
def client(tmp_path, monkeypatch, fake_provider):
    db_path = tmp_path / "plans.db"
    monkeypatch.setattr(trade_plan_repository, "get_settings", lambda: Settings(db_path=str(db_path)))
    trade_plan_repository.init_db()
    # No context manager -> lifespan (and the scheduler) never starts.
    return TestClient(app)


def _poll(client: TestClient, plan_id: int, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = client.get(f"/api/trade-plans/{plan_id}").json()["data"]
        if data["status"] != "running":
            return data
        time.sleep(0.05)
    raise AssertionError(f"trade plan {plan_id} did not finish within {timeout}s")


def test_market_bars_returns_chart_data(client, fake_provider):
    resp = client.get("/api/market/bars", params={"symbol": "aapl", "interval": "1d"})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["symbol"] == "AAPL" and data["market"] == "us" and data["source"] == "yfinance"
    assert len(data["bars"]) == 80
    assert data["bars"][-1]["time"] == "2026-03-21"
    assert data["last_close"] == 101.0
    assert data["change_pct"] == pytest.approx(-0.98, abs=0.01)
    assert fake_provider.calls == [("us", ("AAPL",), timeframes.LOOKBACK_DAYS["1d"], "1d")]


def test_market_bars_unknown_symbol_returns_400(client):
    resp = client.get("/api/market/bars", params={"symbol": "NOPE"})
    assert resp.status_code == 400
    assert "抓不到 NOPE" in resp.json()["message"]


def test_market_bars_bad_timeframe_returns_validation_error(client):
    resp = client.get("/api/market/bars", params={"symbol": "AAPL", "interval": "2h"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_trade_plan_start_poll_succeeded(client, monkeypatch):
    seen: dict = {}

    def fake_analyze(system_prompt_file, user_prompt, model=None, json_schema=None):
        seen.update(prompt=user_prompt, schema=json_schema, model=model)
        return {"result": "", "cost_usd": 0.01, "structured": _plan().model_dump()}

    monkeypatch.setattr(trade_plan_service.ai_service, "analyze", fake_analyze)

    resp = client.post("/api/trade-plans", json={"symbol": "btc-usd", "model": "haiku"})
    assert resp.status_code == 202
    started = resp.json()["data"]
    assert started["status"] == "running"
    assert started["symbol"] == "BTC-USD" and started["market"] == "crypto"

    done = _poll(client, started["id"])
    assert done["status"] == "succeeded"
    assert done["plan"]["direction"] == "bearish"
    assert done["last_close"] == 101.0 and done["as_of"] == "2026-03-21"
    # The plan's market entry is far from this fake data's close -> flagged.
    assert done["metrics"]["risk_pct"] == 18.76
    assert any("市價進場價" in w for w in done["metrics"]["warnings"])
    assert seen["schema"] is trade_plan_service.PLAN_SCHEMA
    assert "### BTC-USD" in seen["prompt"]

    listed = client.get("/api/trade-plans", params={"symbol": "BTC-USD"}).json()["data"]
    assert [item["id"] for item in listed] == [started["id"]]
    assert listed[0]["direction"] == "bearish"
    assert client.get("/api/trade-plans", params={"symbol": "AAPL"}).json()["data"] == []


def test_trade_plan_without_structured_output_fails(client, monkeypatch):
    monkeypatch.setattr(
        trade_plan_service.ai_service, "analyze",
        lambda *a, **k: {"result": "free text", "cost_usd": None, "structured": None},
    )
    started = client.post("/api/trade-plans", json={"symbol": "AAPL"}).json()["data"]
    done = _poll(client, started["id"])
    assert done["status"] == "failed"
    assert "結構化" in done["error"]
    assert done["plan"] is None and done["metrics"] is None


def test_trade_plan_validation_errors_create_no_row(client):
    assert client.post("/api/trade-plans", json={"symbol": "AAPL", "strategy": "nope"}).status_code == 404
    assert client.post("/api/trade-plans", json={"symbol": "AAPL", "model": "gpt"}).status_code == 400
    # The fake source has no 15m bars.
    resp = client.post("/api/trade-plans", json={"symbol": "AAPL", "interval": "15m"})
    assert resp.status_code == 400 and "interval" in resp.json()["message"]
    assert client.get("/api/trade-plans").json()["data"] == []


def test_trade_plan_not_found(client):
    resp = client.get("/api/trade-plans/999")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
