"""market_service / indicators tests: pure offline, no network (no real
yfinance calls).

RSI is checked against hand-built monotonic / flat / mixed series so the
expected shape is known analytically rather than by re-deriving pandas math
in the test. summarize_symbol and build_market_brief are checked against
manually constructed DataFrames; build_market_brief additionally takes a
fake Provider (fetch_all() is a stub) so no network call ever happens.
"""
from __future__ import annotations

import pandas as pd
import pytest

from app.exceptions import UpstreamError
from app.services import indicators, market_service


# ---------------------------------------------------------------------------
# indicators._rsi
# ---------------------------------------------------------------------------

def test_rsi_all_gains_is_100():
    # 30 strictly increasing closes: every delta is a gain, loss is always 0.
    closes = pd.Series([float(v) for v in range(1, 31)])
    rsi = indicators._rsi(closes)
    assert rsi.iloc[-1] == 100.0


def test_rsi_all_losses_is_near_zero():
    # 30 strictly decreasing closes: every delta is a loss, gain is always 0.
    closes = pd.Series([float(v) for v in range(30, 0, -1)])
    rsi = indicators._rsi(closes)
    assert rsi.iloc[-1] == pytest.approx(0.0, abs=1e-6)


def test_rsi_flat_series_is_nan():
    # No movement at all: gain == loss == 0, so gain/loss is 0/0 (undefined).
    closes = pd.Series([100.0] * 30)
    rsi = indicators._rsi(closes)
    assert pd.isna(rsi.iloc[-1])


def test_rsi_mixed_series_within_bounds():
    values = [
        100, 102, 101, 105, 103, 107, 106, 110, 108, 112,
        111, 115, 113, 117, 116, 120, 118, 122, 121, 125,
        123, 127, 126, 130, 128, 132, 131, 135, 133, 137,
    ]
    closes = pd.Series([float(v) for v in values])
    rsi = indicators._rsi(closes)
    last = rsi.iloc[-1]
    assert not pd.isna(last)
    assert 0.0 <= last <= 100.0


# ---------------------------------------------------------------------------
# indicators.resolve / registry
# ---------------------------------------------------------------------------

def test_resolve_none_returns_defaults():
    names = [ind.name for ind in indicators.resolve(None)]
    assert names == ["sma", "sma200", "rsi", "range60"]


def test_resolve_empty_list_means_no_indicators():
    assert indicators.resolve([]) == []


def test_resolve_orders_by_registry_not_request():
    names = [ind.name for ind in indicators.resolve(["rsi", "sma"])]
    assert names == ["sma", "rsi"]


def test_resolve_unknown_name_raises_with_available_list():
    with pytest.raises(ValueError) as exc:
        indicators.resolve(["rsi", "no-such-indicator"])
    assert "no-such-indicator" in str(exc.value)
    assert "可用指標" in str(exc.value)


# ---------------------------------------------------------------------------
# summarize_symbol
# ---------------------------------------------------------------------------

def test_summarize_symbol_produces_expected_lines():
    closes = pd.Series([100.0 + i for i in range(60)])  # steady 60-point uptrend
    df = pd.DataFrame({"Close": closes})

    text = market_service.summarize_symbol("AAPL", df)
    lines = text.splitlines()

    assert lines[0] == "### AAPL"
    assert any(line.startswith("- 最新收盤:") for line in lines)
    assert any(line.startswith("- SMA20 / SMA50:") for line in lines)
    assert any(line.startswith("- RSI(14):") for line in lines)
    assert any(line.startswith("- 近60根 高/低:") for line in lines)
    assert any(line.startswith("- 近10根收盤:") for line in lines)
    # last close is 159.0 -> _fmt renders values in [1, 1000) as "%.2f"
    assert "159.00" in text


def test_summarize_symbol_handles_all_nan_close():
    df = pd.DataFrame({"Close": [float("nan"), float("nan")]})
    text = market_service.summarize_symbol("EMPTY", df)
    assert text == "### EMPTY\n(no data)\n"


def test_summarize_symbol_subset_excludes_unselected():
    df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})
    text = market_service.summarize_symbol("AAPL", df, selected=["rsi"])
    assert "- RSI(14):" in text
    assert "SMA20" not in text
    assert "近60根" not in text
    # Price context is always present regardless of the selection.
    assert "- 最新收盤:" in text
    assert "- 近10根收盤:" in text


def test_summarize_symbol_empty_selection_keeps_price_context_only():
    df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})
    text = market_service.summarize_symbol("AAPL", df, selected=[])
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert [line.split(":")[0] for line in lines] == ["- 最新收盤", "- 近10根收盤"]


def test_optional_indicators_render_with_ohlc_data():
    n = 60
    closes = [100.0 + i for i in range(n)]
    df = pd.DataFrame(
        {
            "Open": closes,
            "High": [c + 1 for c in closes],
            "Low": [c - 1 for c in closes],
            "Close": closes,
            "Volume": [1_000] * n,
        }
    )
    text = market_service.summarize_symbol(
        "AAPL", df, selected=["macd", "bollinger", "atr", "volatility"]
    )
    assert "- MACD(12,26,9):" in text
    assert "- 布林(20,2σ):" in text
    assert "- ATR(14):" in text
    assert "缺 High/Low" not in text
    assert "- 年化波動率" in text


def test_atr_without_high_low_reports_missing_data():
    df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})
    text = market_service.summarize_symbol("AAPL", df, selected=["atr"])
    assert "- ATR(14):—（缺 High/Low 資料）" in text


# ---------------------------------------------------------------------------
# build_market_brief (fake Provider -- no network)
# ---------------------------------------------------------------------------

class _FakeProvider:
    """Stand-in for a real Provider: fetch_all() returns canned data."""

    name = "fake"

    def __init__(self, data):
        self._data = data

    def fetch_all(self, market, symbols, period_days, interval):
        return self._data


def test_build_market_brief_reports_missing_symbol():
    good_df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})
    provider = _FakeProvider({"AAPL": good_df, "BADSYM": None})

    brief = market_service.build_market_brief(
        "us", ["AAPL", "BADSYM"], period_days=60, interval="1d", provider=provider
    )

    assert "美股市場數據" in brief
    assert "### AAPL" in brief
    assert "抓不到資料" in brief
    # BADSYM must appear only in the missing-data note, not as its own data block.
    assert brief.index("BADSYM") > brief.index("抓不到資料")


def test_build_market_brief_without_any_data_raises():
    provider = _FakeProvider({"AAPL": None, "MSFT": None})
    with pytest.raises(UpstreamError, match="AAPL, MSFT"):
        market_service.build_market_brief("us", ["AAPL", "MSFT"], provider=provider)


def test_build_market_brief_includes_provider_name_in_header():
    good_df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})
    provider = _FakeProvider({"AAPL": good_df})

    brief = market_service.build_market_brief(
        "us", ["AAPL"], period_days=60, interval="1d", provider=provider
    )

    assert "來源=fake" in brief


def test_build_market_brief_passes_indicator_selection_through():
    good_df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})
    provider = _FakeProvider({"AAPL": good_df})

    brief = market_service.build_market_brief(
        "us", ["AAPL"], period_days=60, interval="1d", provider=provider,
        selected_indicators=["rsi"],
    )

    assert "- RSI(14):" in brief
    assert "SMA20" not in brief
