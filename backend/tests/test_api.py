"""API tests: validation errors (short-circuited before any DB row is
created) and the async start -> poll -> succeeded/failed flow.

TestClient(app) is used without entering it as a context manager, so
FastAPI's lifespan (and therefore the scheduler) never starts; the temp_db
fixture from conftest.py initializes the database directly instead.
market_service.build_market_brief and ai_service.analyze are always
monkeypatched here -- no real network or claude CLI call ever happens.
"""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.exceptions import UpstreamError
from app.main import app
from app.services import analysis_service


@pytest.fixture
def client(temp_db):
    return TestClient(app)


def _poll_until_done(client: TestClient, analysis_id: int, timeout: float = 5.0, interval: float = 0.05) -> dict:
    """Poll GET /api/analyses/{id} until status leaves 'running' or timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = client.get(f"/api/analyses/{analysis_id}").json()["data"]
        if data["status"] != "running":
            return data
        time.sleep(interval)
    raise AssertionError(f"analysis {analysis_id} did not finish within {timeout}s")


# ---------------------------------------------------------------------------
# Validation errors: rejected before any DB row is created, never touch AI/network.
# ---------------------------------------------------------------------------

def test_bad_model_returns_400_bad_request(client):
    resp = client.post("/api/analyze", json={"market": "us", "model": "not-a-real-model"})
    assert resp.status_code == 400
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "BAD_REQUEST"


def test_bad_interval_returns_400_validation_error(client):
    resp = client.post("/api/analyze", json={"market": "us", "interval": "3d"})
    assert resp.status_code == 400
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"


def test_bad_strategy_returns_404(client):
    resp = client.post(
        "/api/analyze",
        json={"market": "us", "strategy": "no-such-strategy", "symbols": ["AAPL"]},
    )
    assert resp.status_code == 404
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "NOT_FOUND"


def test_too_many_symbols_returns_400(client):
    symbols = [f"SYM{i}" for i in range(21)]
    resp = client.post("/api/analyze", json={"market": "us", "symbols": symbols})
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# data_source validation: unknown name / missing key / unsupported market.
# ---------------------------------------------------------------------------

def test_unknown_data_source_returns_400_listing_available(client):
    resp = client.post(
        "/api/analyze",
        json={"market": "us", "symbols": ["AAPL"], "data_source": "not-a-real-provider"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "yfinance" in body["message"]
    assert "alpaca" in body["message"]
    assert "fmp" in body["message"]


def test_alpaca_without_api_key_returns_400_naming_env_var(client, monkeypatch):
    # Force empty keys regardless of the developer's real .env, so this test
    # doesn't depend on Alpaca never being configured locally.
    from app.core.config import Settings
    from app.services.providers import alpaca_provider

    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="", alpaca_secret_key=""),
    )

    resp = client.post(
        "/api/analyze",
        json={"market": "us", "symbols": ["AAPL"], "data_source": "alpaca"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "ALPACA_API_KEY" in body["message"]


def test_alpaca_unsupported_market_returns_400(client, monkeypatch):
    # is_ready is checked before market support (see analysis_service.resolve_provider),
    # so it must be faked here to reach the market-support check: Alpaca does not
    # support "tw".
    from app.services import providers

    monkeypatch.setattr(providers.PROVIDERS["alpaca"], "is_ready", lambda: True)

    resp = client.post(
        "/api/analyze",
        json={"market": "tw", "symbols": ["2330.TW"], "data_source": "alpaca"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "不支援" in body["message"]


# ---------------------------------------------------------------------------
# indicators: root advertises the registry; unknown names are rejected early.
# ---------------------------------------------------------------------------

def test_root_advertises_indicator_registry(client):
    data = client.get("/api/").json()["data"]
    by_name = {i["name"]: i for i in data["indicators"]}
    assert {"sma", "sma200", "rsi", "range60", "macd", "bollinger", "atr", "volatility"} <= set(
        by_name
    )
    defaults = [i["name"] for i in data["indicators"] if i["default"]]
    assert defaults == ["sma", "sma200", "rsi", "range60"]
    assert by_name["rsi"]["label"] and by_name["rsi"]["description"]


def test_unknown_indicator_returns_400_listing_available(client):
    resp = client.post(
        "/api/analyze",
        json={"market": "us", "symbols": ["AAPL"], "indicators": ["not-an-indicator"]},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "not-an-indicator" in body["message"]
    assert "rsi" in body["message"]


# ---------------------------------------------------------------------------
# Async flow: 202 + running -> poll -> succeeded / failed.
# ---------------------------------------------------------------------------

def test_async_success_flow(client, monkeypatch):
    monkeypatch.setattr(
        analysis_service.market_service, "build_market_brief", lambda *a, **k: "brief"
    )
    monkeypatch.setattr(
        analysis_service.ai_service,
        "analyze",
        lambda *a, **k: {"result": "# ok", "cost_usd": 0.01, "model": "haiku", "session_id": "x"},
    )

    resp = client.post("/api/analyze", json={"market": "us", "symbols": ["AAPL"]})
    assert resp.status_code == 202
    body = resp.json()
    assert body["message"] == "分析已開始"
    data = body["data"]
    assert data["status"] == "running"
    assert data["result"] == ""
    assert data["cost_usd"] is None
    assert data["error"] is None

    done = _poll_until_done(client, data["id"])
    assert done["status"] == "succeeded"
    assert done["result"] == "# ok"
    assert done["cost_usd"] == 0.01


def test_async_failure_flow(client, monkeypatch):
    monkeypatch.setattr(
        analysis_service.market_service, "build_market_brief", lambda *a, **k: "brief"
    )

    def _boom(*args, **kwargs):
        raise UpstreamError("boom")

    monkeypatch.setattr(analysis_service.ai_service, "analyze", _boom)

    resp = client.post("/api/analyze", json={"market": "us", "symbols": ["AAPL"]})
    assert resp.status_code == 202
    analysis_id = resp.json()["data"]["id"]

    done = _poll_until_done(client, analysis_id)
    assert done["status"] == "failed"
    assert "boom" in done["error"]


def test_list_analyses_includes_status(client, monkeypatch):
    monkeypatch.setattr(
        analysis_service.market_service, "build_market_brief", lambda *a, **k: "brief"
    )
    monkeypatch.setattr(
        analysis_service.ai_service,
        "analyze",
        lambda *a, **k: {"result": "# ok", "cost_usd": 0.01, "model": "haiku", "session_id": "x"},
    )

    resp = client.post("/api/analyze", json={"market": "us", "symbols": ["AAPL"]})
    analysis_id = resp.json()["data"]["id"]
    _poll_until_done(client, analysis_id)

    listed = client.get("/api/analyses").json()["data"]
    match = next(item for item in listed if item["id"] == analysis_id)
    assert "status" in match
