"""FinMind client, provider (local price adjustment), chip data and chip strategies.

Fully offline: requests.get / finmind_api.fetch are replaced with fakes.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from app.core.config import Settings
from app.exceptions import BadRequestError, UpstreamError
from app.services import tw_chips
from app.services.backtest import runner
from app.services.backtest.data import PriceData, attach_chips
from app.services.backtest.strategies import get_strategy
from app.services.providers import finmind_api, finmind_provider
from app.services.providers.finmind_provider import AdjustmentEvent, FinMindProvider, adjust_prices


@pytest.fixture(autouse=True)
def _clear_market_wide_cache():
    finmind_provider._market_wide.cache_clear()
    yield
    finmind_provider._market_wide.cache_clear()


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


def _fake_fetch(tables: dict[str, list[dict]], calls: list | None = None):
    """A stand-in for finmind_api.fetch that serves canned rows per dataset."""
    def fetch(dataset, start_date, data_id=None):
        if calls is not None:
            calls.append((dataset, start_date, data_id))
        rows = tables.get(dataset, [])
        if data_id is not None:
            rows = [r for r in rows if r.get("stock_id", data_id) == data_id]
        return pd.DataFrame(rows)
    return fetch


def _price_row(day: str, close: float, volume: int = 1000, stock_id: str = "2317") -> dict:
    return {"date": day, "stock_id": stock_id, "open": close, "max": close, "min": close,
            "close": close, "Trading_Volume": volume}


# --- client ------------------------------------------------------------------

def test_to_stock_id():
    assert finmind_api.to_stock_id("2330.TW") == "2330"
    assert finmind_api.to_stock_id("6488.two") == "6488"
    assert finmind_api.to_stock_id("2330") == "2330"


def test_fetch_sends_token_and_returns_rows(monkeypatch):
    seen = {}

    def fake_get(url, params, headers, timeout):
        seen.update(params=params, headers=headers)
        return _FakeResponse(200, {"status": 200, "msg": "success", "data": [{"date": "2024-01-02"}]})

    monkeypatch.setattr(finmind_api, "get_settings", lambda: Settings(finmind_token="tok"))
    monkeypatch.setattr(finmind_api.requests, "get", fake_get)

    df = finmind_api.fetch("TaiwanStockPrice", date(2024, 1, 1), "2330")

    assert df.to_dict("records") == [{"date": "2024-01-02"}]
    assert seen["headers"] == {"Authorization": "Bearer tok"}
    assert seen["params"] == {"dataset": "TaiwanStockPrice", "start_date": "2024-01-01", "data_id": "2330"}


@pytest.mark.parametrize("status, payload, message", [
    (402, {"status": 402, "msg": "Requests reach the upper limit."}, "上限"),
    (400, {"status": 400, "msg": "Your level is free."}, "Your level is free"),
])
def test_fetch_errors_raise_upstream_error(monkeypatch, status, payload, message):
    monkeypatch.setattr(finmind_api, "get_settings", lambda: Settings(finmind_token=""))
    monkeypatch.setattr(finmind_api.requests, "get", lambda *a, **k: _FakeResponse(status, payload))
    with pytest.raises(UpstreamError, match=message):
        finmind_api.fetch("TaiwanStockPriceAdj", date(2024, 1, 1), "2330")


# --- price adjustment --------------------------------------------------------

def test_adjust_prices_scales_earlier_prices_and_split_volume():
    index = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    bars = pd.DataFrame({"Open": [100.0, 90, 25], "High": [100.0, 90, 25], "Low": [100.0, 90, 25],
                         "Close": [100.0, 90, 25], "Volume": [10.0, 10, 40]}, index=index)
    events = [
        AdjustmentEvent(index[1], 0.9, changes_share_count=False),  # 10-dollar dividend
        AdjustmentEvent(index[2], 0.25, changes_share_count=True),  # 1-to-4 split
    ]

    adjusted = adjust_prices(bars, events)

    assert adjusted["Close"].tolist() == pytest.approx([22.5, 22.5, 25])  # no fake drops left
    assert adjusted["Volume"].tolist() == pytest.approx([40, 40, 40])  # in post-split share units


def test_provider_adjusts_drops_zero_rows_and_clamps_start(monkeypatch):
    calls = []
    tables = {
        "TaiwanStockPrice": [
            _price_row("2024-07-01", 100), _price_row("2024-07-02", 0, 0),  # suspended day
            _price_row("2024-07-03", 95), _price_row("2024-07-04", 96),
        ],
        "TaiwanStockDividendResult": [
            {"date": "2024-07-03", "stock_id": "2317", "before_price": 100, "after_price": 95},
        ],
    }
    monkeypatch.setattr(finmind_api, "fetch", _fake_fetch(tables, calls))

    result = FinMindProvider().fetch_all("tw", ["2317.TW", "9999.TW"], period_days=365 * 60)

    bars = result["2317.TW"]
    assert list(bars.index.strftime("%Y-%m-%d")) == ["2024-07-01", "2024-07-03", "2024-07-04"]
    assert bars["Close"].tolist() == pytest.approx([95, 95, 96])  # ex-dividend gap removed
    assert result["9999.TW"] is None
    assert all(start >= finmind_provider.ADJUSTED_SINCE for _, start, _ in calls)


# --- chip data ---------------------------------------------------------------

def test_institutional_net_groups_investor_types(monkeypatch):
    rows = [
        {"date": "2024-01-02", "stock_id": "2330", "name": "Foreign_Investor", "buy": 500, "sell": 100},
        {"date": "2024-01-02", "stock_id": "2330", "name": "Foreign_Dealer_Self", "buy": 0, "sell": 50},
        {"date": "2024-01-02", "stock_id": "2330", "name": "Investment_Trust", "buy": 10, "sell": 30},
        {"date": "2024-01-02", "stock_id": "2330", "name": "Dealer_self", "buy": 5, "sell": 0},
        {"date": "2024-01-02", "stock_id": "2330", "name": "Dealer_Hedging", "buy": 0, "sell": 1},
    ]
    monkeypatch.setattr(finmind_api, "fetch", _fake_fetch({"TaiwanStockInstitutionalInvestorsBuySell": rows}))

    flows = tw_chips.institutional_net("2330", date(2024, 1, 1))

    assert flows.loc["2024-01-02"].to_dict() == {"ForeignNet": 350, "TrustNet": -20, "DealerNet": 4}


def test_attach_keeps_nan_before_coverage_and_fills_gaps(monkeypatch):
    tables = {
        "TaiwanStockInstitutionalInvestorsBuySell": [
            {"date": "2024-01-03", "stock_id": "2330", "name": "Foreign_Investor", "buy": 9, "sell": 0},
            {"date": "2024-01-05", "stock_id": "2330", "name": "Foreign_Investor", "buy": 0, "sell": 4},
        ],
        "TaiwanStockMarginPurchaseShortSale": [
            {"date": "2024-01-03", "stock_id": "2330", "MarginPurchaseTodayBalance": 70, "ShortSaleTodayBalance": 5},
        ],
    }
    monkeypatch.setattr(finmind_api, "fetch", _fake_fetch(tables))
    bars = pd.DataFrame({"Close": [1.0] * 4}, index=pd.bdate_range("2024-01-02", periods=4))

    out = tw_chips.attach(bars, "2330", {"ForeignNet", "MarginBalance"})

    assert pd.isna(out["ForeignNet"].iloc[0])  # before the data starts: unknown
    assert out["ForeignNet"].iloc[1:].tolist() == [9, 0, -4]  # gap on 01-04 = no flow
    assert pd.isna(out["MarginBalance"].iloc[0])
    assert out["MarginBalance"].iloc[1:].tolist() == [70, 70, 70]  # balances carry forward


def test_attach_chips_skips_non_taiwan_and_notes_failures(monkeypatch):
    bars = pd.DataFrame({"Open": [1.0], "Close": [1.0]}, index=pd.bdate_range("2024-01-02", periods=1))
    us = PriceData(symbol="SPY", bars=bars, source="test", market="us")
    assert attach_chips(us, {"ForeignNet"}) is us

    def failing(*args, **kwargs):
        raise UpstreamError("FinMind 已達每小時請求上限")

    monkeypatch.setattr(finmind_api, "fetch", failing)
    tw = PriceData(symbol="2330.TW", bars=bars, source="test", market="tw")
    result = attach_chips(tw, {"ForeignNet"})
    assert "ForeignNet" not in result.bars
    assert any("籌碼資料抓取失敗" in note for note in result.notes)


# --- chip strategies + runner ------------------------------------------------

def _chip_bars(foreign_net: list[float]) -> pd.DataFrame:
    index = pd.bdate_range("2024-01-01", periods=len(foreign_net))
    closes = [100.0 + i for i in range(len(foreign_net))]
    return pd.DataFrame({"Open": closes, "Close": closes, "ForeignNet": foreign_net}, index=index)


def test_foreign_buying_follows_five_day_streaks():
    net = [float("nan")] * 3 + [1] * 5 + [-1] * 4 + [1] + [-1] * 5
    target = get_strategy("foreign_buying").signal(_chip_bars(net))

    assert not target.iloc[:7].any()
    assert target.iloc[7]  # 5th straight day of net buying
    assert target.iloc[12]  # 4 selling days then a buy: streak broken, still holding
    assert not target.iloc[-1]  # 5th straight day of net selling


def test_compare_skips_chip_strategy_without_chip_data():
    closes = [100.0 + i for i in range(80)]
    bars = pd.DataFrame({"Open": closes, "Close": closes}, index=pd.bdate_range("2024-01-01", periods=80))
    data = PriceData(symbol="SPY", bars=bars, source="test")

    results = runner.compare(data, ["breakout", "foreign_buying"])

    assert [r.strategy.name for r in results] == ["breakout"]
    assert any("略過 foreign_buying" in note and "FinMind" in note for note in results[0].notes)
    with pytest.raises(BadRequestError, match="外資買賣超"):
        runner.run(data, "foreign_buying")


def test_window_waits_for_chip_data_plus_warmup():
    net = [float("nan")] * 100 + [1.0] * 60
    data = PriceData(symbol="2330.TW", bars=_chip_bars(net), source="test", market="tw")

    results = runner.compare(data, ["breakout", "foreign_buying"])

    expected_start = data.bars.index[100 + get_strategy("foreign_buying").warmup_bars]
    assert {r.start for r in results} == {expected_start}
    assert any("外資買賣超資料從" in note for note in results[0].notes)
