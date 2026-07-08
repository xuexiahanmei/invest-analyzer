"""market_service tests: pure offline, no network (no real yfinance calls).

RSI is checked against hand-built monotonic / flat / mixed series so the
expected shape is known analytically rather than by re-deriving pandas math
in the test. summarize_symbol and build_market_brief are checked against
manually constructed DataFrames; build_market_brief additionally
monkeypatches fetch_all so no network call ever happens.
"""
from __future__ import annotations

import pandas as pd
import pytest

from app.services import market_service


# ---------------------------------------------------------------------------
# _rsi
# ---------------------------------------------------------------------------

def test_rsi_all_gains_is_100():
    # 30 strictly increasing closes: every delta is a gain, loss is always 0.
    closes = pd.Series([float(v) for v in range(1, 31)])
    rsi = market_service._rsi(closes)
    assert rsi.iloc[-1] == 100.0


def test_rsi_all_losses_is_near_zero():
    # 30 strictly decreasing closes: every delta is a loss, gain is always 0.
    closes = pd.Series([float(v) for v in range(30, 0, -1)])
    rsi = market_service._rsi(closes)
    assert rsi.iloc[-1] == pytest.approx(0.0, abs=1e-6)


def test_rsi_flat_series_is_nan():
    # No movement at all: gain == loss == 0, so gain/loss is 0/0 (undefined).
    closes = pd.Series([100.0] * 30)
    rsi = market_service._rsi(closes)
    assert pd.isna(rsi.iloc[-1])


def test_rsi_mixed_series_within_bounds():
    values = [
        100, 102, 101, 105, 103, 107, 106, 110, 108, 112,
        111, 115, 113, 117, 116, 120, 118, 122, 121, 125,
        123, 127, 126, 130, 128, 132, 131, 135, 133, 137,
    ]
    closes = pd.Series([float(v) for v in values])
    rsi = market_service._rsi(closes)
    last = rsi.iloc[-1]
    assert not pd.isna(last)
    assert 0.0 <= last <= 100.0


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


# ---------------------------------------------------------------------------
# build_market_brief (fetch_all monkeypatched -- no network)
# ---------------------------------------------------------------------------

def test_build_market_brief_reports_missing_symbol(monkeypatch):
    good_df = pd.DataFrame({"Close": [100.0 + i for i in range(60)]})

    def fake_fetch_all(symbols, period_days=120, interval="1d"):
        return {"AAPL": good_df, "BADSYM": None}

    monkeypatch.setattr(market_service, "fetch_all", fake_fetch_all)

    brief = market_service.build_market_brief("us", ["AAPL", "BADSYM"], period_days=60, interval="1d")

    assert "美股市場數據" in brief
    assert "### AAPL" in brief
    assert "抓不到資料" in brief
    # BADSYM must appear only in the missing-data note, not as its own data block.
    assert brief.index("BADSYM") > brief.index("抓不到資料")
