"""Backtest API: strategy list, chart-ready response shape, error mapping.

The data loader is monkeypatched with synthetic bars -- no network.
"""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import backtest_service
from app.services.backtest.data import PriceData


@pytest.fixture
def client():
    return TestClient(app)


def _uptrend_then_crash() -> pd.DataFrame:
    closes = [100 * 1.001**i for i in range(300)]
    closes += [closes[-1] * 0.7] + [closes[-1] * 0.7] * 5
    index = pd.bdate_range("2020-01-01", periods=len(closes))
    return pd.DataFrame(
        {"Open": closes, "High": closes, "Low": closes, "Close": closes, "Volume": [1000.0] * len(closes)},
        index=index,
    )


@pytest.fixture
def fake_loader(monkeypatch):
    calls = {}

    def load(symbol, provider_name, start, warmup_bars):
        calls.update(symbol=symbol, provider=provider_name, warmup=warmup_bars)
        return PriceData(symbol=symbol, bars=_uptrend_then_crash(), source="fake")

    monkeypatch.setattr(backtest_service, "load_from_provider", load)
    return calls


def test_list_strategies(client):
    body = client.get("/api/backtest/strategies").json()
    names = [s["name"] for s in body["data"]]
    assert {"trend_200ma", "breakout", "volume_breakout", "foreign_buying"} <= set(names)
    assert body["data"][0].keys() == {"name", "label", "description", "required_columns"}


def test_run_returns_chart_ready_data(client, fake_loader):
    resp = client.post(
        "/api/backtest",
        json={"symbol": "spy", "strategies": ["trend_200ma", "breakout"], "data_source": "yfinance", "cost": 0},
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert fake_loader == {"symbol": "SPY", "provider": "yfinance", "warmup": 220}
    assert data["start"] == data["bars"][0]["time"]  # the chart shows exactly the backtest window
    assert len(data["bars"]) == len(data["benchmark_equity"]) == len(data["runs"][0]["equity"])
    trend = data["runs"][0]
    assert trend["strategy"]["name"] == "trend_200ma"
    assert trend["trade_stats"]["count"] == len(trend["trades"]) == 1
    assert trend["trades"][0]["exit_date"] > trend["trades"][0]["entry_date"]
    assert trend["interpretation"] and not trend["interpretation"][0].startswith("- ")


def test_run_unknown_strategy_is_400(client, fake_loader):
    resp = client.post("/api/backtest", json={"symbol": "SPY", "strategies": ["nope"]})
    assert resp.status_code == 400
    assert "nope" in resp.json()["message"]


def test_run_rejects_start_after_end(client, fake_loader):
    resp = client.post(
        "/api/backtest",
        json={"symbol": "SPY", "strategies": ["breakout"], "start": "2024-01-01", "end": "2023-01-01"},
    )
    assert resp.status_code == 400


def test_network_failure_becomes_502(client, monkeypatch):
    def boom(*args, **kwargs):
        raise ConnectionError("timed out")

    monkeypatch.setattr(backtest_service, "load_from_provider", boom)
    resp = client.post("/api/backtest", json={"symbol": "SPY", "strategies": ["breakout"]})
    assert resp.status_code == 502
    assert "timed out" in resp.json()["message"]
