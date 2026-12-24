"""market_context tests: canned Yahoo / FinMind answers in, brief lines out.

conftest.py cuts the module's network lookups for every test; the ones here
replace them with canned data.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from app.exceptions import UpstreamError
from app.services import market_context, market_service, trade_plan_service


def _serve(monkeypatch, lookup: str, answer) -> None:
    monkeypatch.setattr(market_context, lookup, lambda *args: answer)


# ---------------------------------------------------------------------------
# Earnings date
# ---------------------------------------------------------------------------

def test_next_earnings_date_with_expected_eps(monkeypatch):
    day = date.today() + timedelta(days=9)
    _serve(monkeypatch, "_earnings_calendar", {"Earnings Date": [day], "Earnings Average": 2.916})
    assert market_context.symbol_lines("AAPL", "us") == [f"- 下次財報日:{day}(9 天後,市場預期 EPS 2.92)"]


def test_earnings_date_range_counts_down_to_the_first_day(monkeypatch):
    first, last = date.today() + timedelta(days=3), date.today() + timedelta(days=7)
    _serve(monkeypatch, "_earnings_calendar", {"Earnings Date": [last, first]})
    assert market_context.symbol_lines("AAPL", "us") == [f"- 下次財報日:{first} 到 {last} 之間(3 天後)"]


def test_past_or_missing_earnings_date(monkeypatch):
    past = date.today() - timedelta(days=30)
    _serve(monkeypatch, "_earnings_calendar", {"Earnings Date": [past]})
    assert f"上次是 {past}" in market_context.symbol_lines("AAPL", "us")[0]
    _serve(monkeypatch, "_earnings_calendar", {})
    assert "查不到" in market_context.symbol_lines("SPY", "us")[0]


def test_crypto_has_no_symbol_lines():
    assert market_context.symbol_lines("BTC-USD", "crypto") == []


# ---------------------------------------------------------------------------
# Taiwan chips
# ---------------------------------------------------------------------------

def _chips(days: int = 25) -> tuple[pd.DataFrame, pd.DataFrame]:
    index = pd.bdate_range("2026-11-02", periods=days)
    flows = pd.DataFrame(
        {"ForeignNet": 1_000_000.0, "TrustNet": -2_000.0, "DealerNet": 0.0}, index=index
    )
    margin = [1000.0] * (days - 1) + [1100.0]
    return flows, pd.DataFrame({"MarginBalance": margin, "ShortBalance": 0.0}, index=index)


def test_chip_lines_convert_shares_to_lots_and_sum_windows(monkeypatch):
    _serve(monkeypatch, "_chip_frames", _chips())
    text = "\n".join(market_context.symbol_lines("2330.TW", "tw"))
    assert "截至 2026-12-04,單位:張" in text
    assert "外資買賣超近 5 日(舊→新):+1,000、+1,000、+1,000、+1,000、+1,000(5 日合計 +5,000,20 日合計 +20,000)" in text
    assert "投信買賣超近 5 日(舊→新):-2、-2、-2、-2、-2(5 日合計 -10,20 日合計 -40)" in text
    assert "融資餘額:1,100(較 5 日前 +10.0%)" in text
    assert "融券餘額:0\n" in f"{text}\n"  # a zero base has no percentage


def test_chip_failure_keeps_the_readable_reason(monkeypatch):
    def quota(_symbol):
        raise UpstreamError("FinMind 已達每小時請求上限")

    monkeypatch.setattr(market_context, "_chip_frames", quota)
    assert "- 籌碼:抓取失敗(FinMind 已達每小時請求上限)" in market_context.symbol_lines("2330.TW", "tw")


def test_stock_without_chip_data(monkeypatch):
    empty = pd.DataFrame(columns=["ForeignNet"]), pd.DataFrame(columns=["MarginBalance"])
    _serve(monkeypatch, "_chip_frames", empty)
    assert "- 籌碼:FinMind 沒有這檔的資料" in market_context.symbol_lines("9999.TW", "tw")


# ---------------------------------------------------------------------------
# Macro releases
# ---------------------------------------------------------------------------

def _release_rows(rows: list[tuple]) -> pd.DataFrame:
    """rows: (name, time, period, actual, expected, last, revised), as Yahoo returns them."""
    columns = ["Event", "Event Time", "For", "Actual", "Expected", "Last", "Revised"]
    return pd.DataFrame(rows, columns=columns).set_index("Event")


def test_macro_section_keeps_key_releases_in_time_order(monkeypatch):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    past, future = pd.Timestamp(now - timedelta(days=2)), pd.Timestamp(now + timedelta(days=5))
    nan = float("nan")
    _serve(monkeypatch, "_releases", _release_rows([
        ("Non-Farm Payrolls", future, "Dec", nan, 150.0, -6.0, nan),
        ("EIA Wkly Crude Stk*", past, None, 1.0, nan, 2.0, nan),  # not a key release
        ("PCE Price Index YY *", past, "Nov", 3.8, nan, 3.8, 3.9),
        ("Retail Sales MM", past, "Nov", nan, nan, 0.2, nan),
    ]))
    lines = market_context.macro_section("us").splitlines()

    assert lines[0].startswith("## 總經事件")
    assert len(lines) == 4  # header + three key releases
    assert "PCE 年增率(%)[Nov]:實際 3.8,前值 3.8(修正為 3.9)" in "\n".join(lines[1:3])
    assert "零售銷售月增率(%)[Nov]:實際值未提供,前值 0.2" in "\n".join(lines[1:3])
    assert lines[3].endswith("非農就業人數(千人)[Dec]:尚未公布,市場預期 150,前值 -6")


def test_macro_times_use_each_countrys_clock(monkeypatch):
    release_time = pd.Timestamp("2026-12-23 13:30", tz="UTC")
    _serve(monkeypatch, "_releases", _release_rows([
        ("CPI YY, NSA", release_time, "Nov", 3.7, float("nan"), 3.6, float("nan")),
        ("CPI YY NSA*", release_time, "Nov", 2.5, float("nan"), 2.4, float("nan")),
    ]))
    text = market_context.macro_section("tw")  # Taiwan's calendar plus the US one
    assert "2026-12-23 08:30(美東)美國 CPI 年增率(%)" in text
    assert "2026-12-23 21:30(台北)台灣 CPI 年增率(%)" in text


def test_macro_failure_and_quiet_period(monkeypatch):
    assert "查詢失敗" in market_context.macro_section("us")  # offline fixture
    _serve(monkeypatch, "_releases", _release_rows([]))
    assert "沒有重要數據" in market_context.macro_section("us")


# ---------------------------------------------------------------------------
# Both AI prompts carry the context
# ---------------------------------------------------------------------------

@pytest.fixture
def bars() -> pd.DataFrame:
    closes = [100.0 + i for i in range(60)]
    return pd.DataFrame(
        {"Open": closes, "High": closes, "Low": closes, "Close": closes, "Volume": 1000.0},
        index=pd.date_range("2026-10-01", periods=60),
    )


def test_analysis_brief_and_plan_prompt_include_context(monkeypatch, bars):
    class Provider:
        name = "fake"

        def fetch_all(self, market, symbols, period_days, interval):
            return {sym: bars for sym in symbols}

    monkeypatch.setattr(market_context, "symbol_lines", lambda sym, market: [f"- 籌碼行 {sym}"])
    monkeypatch.setattr(market_context, "macro_section", lambda market: "## 總經事件段落")

    brief = market_service.build_market_brief("tw", ["2330.TW", "2317.TW"], provider=Provider())
    assert brief.index("### 2330.TW") < brief.index("- 籌碼行 2330.TW") < brief.index("### 2317.TW")
    assert brief.index("- 籌碼行 2317.TW") < brief.index("## 總經事件段落")

    prompt = trade_plan_service.build_prompt("2330.TW", "tw", "1d", "fake", bars)
    assert "- 籌碼行 2330.TW" in prompt and "## 總經事件段落" in prompt
