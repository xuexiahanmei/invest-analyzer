"""Provider tests: fully offline, no real HTTP calls.

The registry (providers/__init__.py) is checked directly. FinMind lives in
test_finmind.py. Alpaca and FMP are
checked by monkeypatching their module-level `requests.get` with a fake that
returns a hand-built `_FakeResponse` (status_code / json() / text), so the
REST-parsing logic is exercised without ever touching the network. yfinance's
fetch_all() is not covered here since it would require a real network call
(it's covered by the online smoke check in the task self-check step and
indirectly by test_market_service.py, which fakes the whole Provider).
"""
from __future__ import annotations

import traceback

import pandas as pd
import pytest

from app.core.config import Settings
from app.exceptions import UpstreamError
from app.services import providers as providers_pkg
from app.services.providers import alpaca_provider, fmp_provider, yfinance_provider
from app.services.timeframes import LOOKBACK_DAYS


class _FakeResponse:
    """Minimal stand-in for requests.Response, enough for our provider code."""

    def __init__(self, status_code: int = 200, payload=None, text: str = ""):
        self.status_code = status_code
        self._payload = {} if payload is None else payload
        self.text = text

    def json(self):
        return self._payload


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------

def test_registry_contains_all_providers():
    assert set(providers_pkg.PROVIDERS.keys()) == {"yfinance", "alpaca", "fmp", "finmind"}


def test_get_provider_known_name_returns_matching_instance():
    provider = providers_pkg.get_provider("yfinance")
    assert provider is not None
    assert provider.name == "yfinance"


def test_get_provider_unknown_name_returns_none():
    assert providers_pkg.get_provider("does-not-exist") is None


def test_providers_info_shape_and_sorted_markets():
    info = providers_pkg.providers_info()
    assert len(info) == 4
    names = {item["name"] for item in info}
    assert names == {"yfinance", "alpaca", "fmp", "finmind"}
    for item in info:
        assert set(item.keys()) == {"name", "label", "ready", "markets", "intervals"}
        assert isinstance(item["ready"], bool)
        assert item["markets"] == sorted(item["markets"])
        assert item["intervals"] == sorted(item["intervals"])


def test_every_supported_interval_has_a_default_lookback():
    for provider in providers_pkg.PROVIDERS.values():
        assert provider.supported_intervals <= set(LOOKBACK_DAYS), provider.name


# ---------------------------------------------------------------------------
# yfinance: is_ready only (fetch_all needs real network, covered elsewhere)
# ---------------------------------------------------------------------------

def test_yfinance_is_ready_is_always_true():
    assert yfinance_provider.YFinanceProvider().is_ready() is True


# ---------------------------------------------------------------------------
# Alpaca
# ---------------------------------------------------------------------------

def test_alpaca_is_ready_reflects_settings(monkeypatch):
    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="k", alpaca_secret_key="s"),
    )
    assert alpaca_provider.AlpacaProvider().is_ready() is True

    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="", alpaca_secret_key=""),
    )
    assert alpaca_provider.AlpacaProvider().is_ready() is False


def test_alpaca_fetch_all_normalizes_columns_sorts_and_marks_missing_symbol(monkeypatch):
    def fake_get(url, headers=None, params=None, timeout=None):
        assert url == alpaca_provider._STOCKS_URL
        # Bars arrive newest-first here to prove fetch_all sorts ascending.
        bars = {
            "AAPL": [
                {"t": "2024-01-02T14:30:00Z", "o": 2, "h": 3, "l": 1.5, "c": 2.5, "v": 200},
                {"t": "2024-01-01T14:30:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 100},
            ]
        }
        return _FakeResponse(200, {"bars": bars})

    monkeypatch.setattr(alpaca_provider.requests, "get", fake_get)
    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="k", alpaca_secret_key="s"),
    )

    provider = alpaca_provider.AlpacaProvider()
    result = provider.fetch_all("us", ["AAPL", "MSFT"], period_days=30, interval="1d")

    assert result["MSFT"] is None  # missing from the response -> None, not an error
    df = result["AAPL"]
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert df.index.is_monotonic_increasing
    assert df["Close"].iloc[0] == 1.5  # 2024-01-01 sorts first
    assert df["Close"].iloc[-1] == 2.5


def test_alpaca_fetch_all_converts_crypto_symbol_both_ways(monkeypatch):
    captured = {}

    def fake_get(url, headers=None, params=None, timeout=None):
        captured["url"] = url
        captured["symbols_param"] = params["symbols"]
        return _FakeResponse(200, {"bars": {"BTC/USD": [
            {"t": "2024-01-01T00:00:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 10},
        ]}})

    monkeypatch.setattr(alpaca_provider.requests, "get", fake_get)
    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="k", alpaca_secret_key="s"),
    )

    provider = alpaca_provider.AlpacaProvider()
    result = provider.fetch_all("crypto", ["BTC-USD"], period_days=30, interval="1d")

    assert captured["url"] == alpaca_provider._CRYPTO_URL
    assert captured["symbols_param"] == "BTC/USD"  # request uses Alpaca's slash form
    assert "BTC-USD" in result  # but the returned dict keeps the watchlist spelling
    assert result["BTC-USD"] is not None


def test_alpaca_follows_next_page_token_up_to_three_extra_pages(monkeypatch):
    calls = []

    def fake_get(url, headers=None, params=None, timeout=None):
        calls.append(params.get("page_token"))
        page = len(calls)
        bars = {"AAPL": [
            {"t": f"2024-01-0{page}T00:00:00Z", "o": 1, "h": 1, "l": 1, "c": float(page), "v": 1},
        ]}
        # Keep offering a next page forever; the provider must stop after 3 extra pages.
        return _FakeResponse(200, {"bars": bars, "next_page_token": f"tok{page}"})

    monkeypatch.setattr(alpaca_provider.requests, "get", fake_get)
    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="k", alpaca_secret_key="s"),
    )

    provider = alpaca_provider.AlpacaProvider()
    result = provider.fetch_all("us", ["AAPL"], period_days=30, interval="1d")

    assert len(calls) == 4  # 1 initial page + at most 3 more
    assert len(result["AAPL"]) == 4


def test_alpaca_401_raises_upstream_error(monkeypatch):
    def fake_get(url, headers=None, params=None, timeout=None):
        return _FakeResponse(401, {}, text="unauthorized")

    monkeypatch.setattr(alpaca_provider.requests, "get", fake_get)
    monkeypatch.setattr(
        alpaca_provider, "get_settings",
        lambda: Settings(alpaca_api_key="bad", alpaca_secret_key="bad"),
    )

    provider = alpaca_provider.AlpacaProvider()
    with pytest.raises(UpstreamError, match="ALPACA_API_KEY"):
        provider.fetch_all("us", ["AAPL"], period_days=30, interval="1d")


# ---------------------------------------------------------------------------
# FMP
# ---------------------------------------------------------------------------

def test_fmp_is_ready_reflects_settings(monkeypatch):
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))
    assert fmp_provider.FMPProvider().is_ready() is True

    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key=""))
    assert fmp_provider.FMPProvider().is_ready() is False


def test_fmp_daily_history_is_reversed_to_ascending(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        assert url.endswith("/stable/historical-price-eod/full")
        # FMP returns newest-first.
        return _FakeResponse(200, [
            {"symbol": "AAPL", "date": "2024-01-02", "open": 2, "high": 3, "low": 1, "close": 2.5, "volume": 200},
            {"symbol": "AAPL", "date": "2024-01-01", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 100},
        ])

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))

    provider = fmp_provider.FMPProvider()
    result = provider.fetch_all("us", ["AAPL"], period_days=30, interval="1d")

    df = result["AAPL"]
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert df["Close"].iloc[0] == 1.5  # oldest first after the reversal
    assert df["Close"].iloc[-1] == 2.5


def test_fmp_converts_crypto_symbol_both_ways(monkeypatch):
    captured = {}

    def fake_get(url, params=None, timeout=None):
        captured["symbol"] = params["symbol"]
        return _FakeResponse(200, [
            {"date": "2024-01-01", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 10},
        ])

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))

    provider = fmp_provider.FMPProvider()
    result = provider.fetch_all("crypto", ["BTC-USD"], period_days=30, interval="1d")

    assert captured["symbol"] == "BTCUSD"  # the request uses FMP's no-dash form
    assert "BTC-USD" in result  # but the returned dict keeps the watchlist spelling
    assert result["BTC-USD"] is not None


def test_fmp_404_returns_none_for_that_symbol(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return _FakeResponse(404, {}, text="not found")

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))

    provider = fmp_provider.FMPProvider()
    result = provider.fetch_all("us", ["NOSUCH"], period_days=30, interval="1d")
    assert result["NOSUCH"] is None


def test_fmp_empty_history_returns_none(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return _FakeResponse(200, [])

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))

    provider = fmp_provider.FMPProvider()
    result = provider.fetch_all("us", ["AAPL"], period_days=30, interval="1d")
    assert result["AAPL"] is None


def test_fmp_429_raises_upstream_error(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return _FakeResponse(429, {}, text="rate limited")

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))

    provider = fmp_provider.FMPProvider()
    with pytest.raises(UpstreamError, match="250"):
        provider.fetch_all("us", ["AAPL"], period_days=30, interval="1d")


@pytest.mark.parametrize("interval, segment", [("15m", "15min"), ("4h", "4hour")])
def test_fmp_intraday_uses_resolution_path_segment(monkeypatch, interval, segment):
    captured = {}

    def fake_get(url, params=None, timeout=None):
        captured.update(url=url, symbol=params["symbol"])
        return _FakeResponse(200, [
            {"date": "2024-01-01 09:30:00", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 10},
        ])

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key="k"))

    provider = fmp_provider.FMPProvider()
    result = provider.fetch_all("us", ["AAPL"], period_days=30, interval=interval)

    assert captured["url"].endswith(f"/stable/historical-chart/{segment}")
    assert captured["symbol"] == "AAPL"
    assert result["AAPL"] is not None


@pytest.mark.parametrize("interval", ["1d", "15m"])
def test_fmp_connection_error_never_exposes_the_api_key(monkeypatch, interval):
    """requests quotes the URL (key included) in its errors; ours must not carry it on."""
    secret = "FAKE-KEY-123"

    def fake_get(url, params=None, timeout=None):
        raise fmp_provider.requests.ConnectionError(f"Max retries exceeded with url: {url}?apikey={params['apikey']}")

    monkeypatch.setattr(fmp_provider.requests, "get", fake_get)
    monkeypatch.setattr(fmp_provider, "get_settings", lambda: Settings(fmp_api_key=secret))

    with pytest.raises(UpstreamError) as caught:
        fmp_provider.FMPProvider().fetch_all("us", ["AAPL"], period_days=30, interval=interval)
    assert "FMP 連線失敗" in caught.value.message
    assert secret not in caught.value.message
    assert secret not in "".join(traceback.format_exception(caught.value))
