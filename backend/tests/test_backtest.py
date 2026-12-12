"""Backtest: engine fills, stats, trend_200ma rules, CSV loading, end-to-end run.

All offline -- synthetic bars only, no network.
"""
from __future__ import annotations

import pandas as pd
import pytest

from app.exceptions import BadRequestError
from app.services.backtest import metrics, report, runner
from app.services.backtest.data import PriceData, guess_market, implausible_move_warnings, load_csv
from app.services.backtest.engine import Trade, simulate
from app.services.backtest.strategies import get_strategy


def _bars(
    opens: list[float], closes: list[float], volumes: list[float] | None = None, start: str = "2024-01-01"
) -> pd.DataFrame:
    index = pd.bdate_range(start, periods=len(closes))
    bars = pd.DataFrame({"Open": opens, "Close": closes}, index=index)
    if volumes is not None:
        bars["Volume"] = volumes
    return bars


def _breakout_path() -> list[float]:
    """Flat at 100 for 60 bars, breaks out to 110 (bar 60), holds, then drops to 90 (bar 71)."""
    return [100.0] * 60 + [110.0] * 11 + [90.0]


def _trade(return_pct: float, days: int = 10) -> Trade:
    day = pd.Timestamp("2024-01-01")
    return Trade(day, 100.0, day + pd.Timedelta(days=days), 100.0, return_pct, days, False)


def _uptrend_then_crash(n_up: int = 300, crash: float = 0.7) -> list[float]:
    """Steady +0.1%/day for n_up bars, then one bar that drops to `crash` x."""
    closes = [100 * 1.001**i for i in range(n_up)]
    return closes + [closes[-1] * crash]


# --- engine ------------------------------------------------------------------

def test_simulate_fills_at_next_open_and_charges_costs():
    bars = _bars(opens=[10, 11, 12, 13, 14], closes=[10.5, 11.5, 12.5, 13.5, 14.5])
    target = pd.Series([False, True, True, False, False], index=bars.index)

    sim = simulate(bars, target, cost=0.01)

    # Signal after bar 1's close -> buy at bar 2's open; exit signal after bar 3 -> sell at bar 4's open.
    assert len(sim.trades) == 1
    trade = sim.trades[0]
    assert (trade.entry_date, trade.entry_price) == (bars.index[2], 12)
    assert (trade.exit_date, trade.exit_price) == (bars.index[4], 14)
    expected = 14 / 12 * 0.99**2 - 1
    assert trade.return_pct == pytest.approx(expected * 100)
    assert sim.equity.iloc[-1] == pytest.approx(1 + expected)
    assert sim.in_market.tolist() == [False, False, True, True, False]


def test_simulate_marks_open_trade_at_last_close():
    bars = _bars(opens=[10, 10, 10], closes=[10, 11, 12])
    target = pd.Series([True, True, True], index=bars.index)

    sim = simulate(bars, target, cost=0.01)

    trade = sim.trades[-1]
    assert trade.is_open
    assert trade.exit_price == 12
    assert trade.return_pct == pytest.approx((12 / 10 * 0.99 - 1) * 100)  # exit cost not charged


# --- metrics -----------------------------------------------------------------

def test_trade_stats_reports_more_than_win_rate():
    stats = metrics.trade_stats([_trade(10), _trade(-5), _trade(20), _trade(-5)])

    assert stats.count == 4
    assert stats.win_rate_pct == pytest.approx(50)
    assert stats.avg_win_pct == pytest.approx(15)
    assert stats.avg_loss_pct == pytest.approx(-5)
    assert stats.payoff_ratio == pytest.approx(3)
    assert stats.expectancy_pct == pytest.approx(5)
    assert stats.profit_factor == pytest.approx(3)
    assert stats.expectancy_ci is None  # fewer than MIN_TRADES_FOR_CI


def test_trade_stats_without_trades():
    stats = metrics.trade_stats([])
    assert stats.count == 0
    assert stats.win_rate_pct is None
    assert stats.profit_factor is None


def test_bootstrap_ci_brackets_the_mean():
    values = [float(v) for v in range(-5, 15)]
    low, high = metrics.bootstrap_mean_ci(values)
    assert low < sum(values) / len(values) < high


def test_equity_stats_drawdown_and_exposure():
    index = pd.to_datetime(["2020-01-01", "2020-06-01", "2021-01-01", "2022-01-01"])
    equity = pd.Series([1.0, 1.2, 0.9, 1.5], index=index)
    in_market = pd.Series([False, True, True, True], index=index)

    stats = metrics.equity_stats(equity, in_market)

    assert stats.total_return_pct == pytest.approx(50)
    assert stats.max_drawdown_pct == pytest.approx(-25)
    assert stats.exposure_pct == pytest.approx(75)
    years = (index[-1] - index[0]).days / 365.25
    assert stats.cagr_pct == pytest.approx((1.5 ** (1 / years) - 1) * 100)


def test_yearly_returns_chain_from_starting_capital():
    index = pd.to_datetime(["2020-01-02", "2020-12-31", "2021-12-31"])
    yearly = metrics.yearly_returns(pd.Series([1.0, 1.1, 0.99], index=index))
    assert yearly.loc[2020] == pytest.approx(10)
    assert yearly.loc[2021] == pytest.approx(-10)


# --- trend_200ma -------------------------------------------------------------

def test_trend_200ma_enters_only_on_a_month_end_after_warmup():
    closes = _uptrend_then_crash()[:-1]
    bars = _bars(closes, closes)
    strategy = get_strategy("trend_200ma")

    target = strategy.signal(bars)

    first_buy = target.idxmax()
    assert target.any()
    assert bars.index.get_loc(first_buy) >= strategy.warmup_bars
    next_bar = bars.index[bars.index.get_loc(first_buy) + 1]
    assert next_bar.month != first_buy.month  # last bar of its month


def test_trend_200ma_exits_on_the_close_below_sma200():
    closes = _uptrend_then_crash()
    bars = _bars(closes, closes)

    target = get_strategy("trend_200ma").signal(bars)

    assert target.iloc[-2]  # holding before the crash
    assert not target.iloc[-1]  # crash close is below SMA200 -> exit at next open


def test_breakout_enters_on_new_high_and_exits_on_new_low():
    closes = _breakout_path()
    target = get_strategy("breakout").signal(_bars(closes, closes))

    assert not target.iloc[:60].any()
    assert target.iloc[60]  # 110 > prior 55-day high of 100
    assert target.iloc[70]
    assert not target.iloc[71]  # 90 < prior 20-day low of 100


@pytest.mark.parametrize("breakout_volume, enters", [(1200, False), (1500, True), (2000, True)])
def test_volume_breakout_needs_1_5x_average_volume(breakout_volume, enters):
    closes = _breakout_path()
    volumes = [1000.0] * len(closes)
    volumes[60] = breakout_volume

    target = get_strategy("volume_breakout").signal(_bars(closes, closes, volumes))

    assert bool(target.iloc[60]) is enters


def test_unknown_strategy_is_a_bad_request():
    with pytest.raises(BadRequestError):
        get_strategy("no_such_strategy")


# --- data --------------------------------------------------------------------

def test_guess_market():
    assert guess_market("SPY") == "us"
    assert guess_market("2330.TW") == "tw"
    assert guess_market("btc-usd") == "crypto"


def test_load_csv_scales_prices_by_adj_close(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text(
        "Date,Open,Close,Adj Close\n2024-01-02,10,20,10\n2024-01-03,22,24,12\n", encoding="utf-8"
    )

    data = load_csv(path)

    assert data.bars["Open"].tolist() == pytest.approx([5, 11])
    assert data.bars["Close"].tolist() == pytest.approx([10, 12])
    assert any("Adj Close" in note for note in data.notes)


def test_load_csv_accepts_lowercase_and_missing_open(tmp_path):
    path = tmp_path / "mine.csv"
    path.write_text("date,close\n2024-01-03,11\n2024-01-02,10\n", encoding="utf-8")

    data = load_csv(path)

    assert data.symbol == "mine"
    assert data.bars.index.is_monotonic_increasing
    assert data.bars["Open"].tolist() == data.bars["Close"].tolist() == [10, 11]
    assert any("Open" in note for note in data.notes)


def test_load_csv_keeps_volume(tmp_path):
    path = tmp_path / "v.csv"
    path.write_text("date,close,VOLUME\n2024-01-02,10,500\n2024-01-03,11,\n", encoding="utf-8")

    bars = load_csv(path).bars

    assert bars["Volume"].tolist() == [500, 0]  # a missing volume counts as no trades


def test_load_csv_repairs_zero_open(tmp_path):
    path = tmp_path / "z.csv"
    path.write_text("Date,Open,Close\n2024-01-02,10,10\n2024-01-03,0,11\n", encoding="utf-8")

    data = load_csv(path)

    assert data.bars["Open"].tolist() == [10, 11]  # trading at 0 would wipe out the equity
    assert any("開盤價為 0" in note for note in data.notes)


@pytest.mark.parametrize("filename, jump, warned", [
    ("2330.TW.csv", 1.15, True),   # +15% is impossible under Taiwan's ±10% limit
    ("2330.TW.csv", 1.09, False),
    ("AAPL.csv", 1.15, False),     # plausible for a US stock
    ("AAPL.csv", 0.5, True),
])
def test_implausible_daily_moves_depend_on_market(tmp_path, filename, jump, warned):
    path = tmp_path / filename
    path.write_text(f"Date,Close\n2024-01-02,100\n2024-01-03,{100 * jump}\n", encoding="utf-8")
    data = load_csv(path)

    warnings = implausible_move_warnings(
        data.bars, data.market, since=data.bars.index[0], until=data.bars.index[-1]
    )

    assert bool(warnings) is warned


@pytest.mark.parametrize("bad_bar, warned", [(10, False), (100, True)])
def test_data_warnings_only_cover_the_backtest_window(bad_bar, warned):
    closes = [100.0] * 200
    closes[bad_bar] = 170.0  # +70% for one day, then back
    data = PriceData(symbol="X", bars=_bars(closes, closes), source="test")

    result = runner.run(data, "breakout")  # window opens after 56 warm-up bars

    assert bool(result.warnings) is warned


def test_load_csv_without_close_is_a_bad_request(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Date,Open\n2024-01-02,10\n", encoding="utf-8")
    with pytest.raises(BadRequestError, match="Close"):
        load_csv(path)


# --- runner + report ---------------------------------------------------------

def test_run_end_to_end_from_csv(tmp_path):
    closes = _uptrend_then_crash() + [70.0] * 5
    bars = _bars(closes, closes)
    path = tmp_path / "trend.csv"
    bars.rename_axis("Date").to_csv(path)

    result = runner.run(load_csv(path), "trend_200ma", cost=0.0)

    warmup = get_strategy("trend_200ma").warmup_bars
    assert result.start == bars.index[warmup]
    assert result.trade_stats.count == 1
    assert not result.trades[0].is_open
    assert result.benchmark_stats.exposure_pct == 100
    text = report.format_report(result, show_trades=True)
    for section in ("績效:策略 vs 買進持有", "勝率", "每筆期望值", "逐年報酬", "交易明細"):
        assert section in text


def test_compare_measures_every_strategy_on_the_same_window():
    closes = _uptrend_then_crash()
    data = PriceData(symbol="X", bars=_bars(closes, closes, [1000.0] * len(closes)), source="test")

    results = runner.compare(data, ["breakout", "volume_breakout", "trend_200ma"])

    longest_warmup = get_strategy("trend_200ma").warmup_bars
    assert [r.strategy.name for r in results] == ["breakout", "volume_breakout", "trend_200ma"]
    assert {r.start for r in results} == {data.bars.index[longest_warmup]}
    assert len({r.benchmark_stats.total_return_pct for r in results}) == 1


def test_volume_strategy_without_volume_is_a_bad_request():
    closes = _breakout_path()
    data = PriceData(symbol="X", bars=_bars(closes, closes), source="test")
    with pytest.raises(BadRequestError, match="成交量"):
        runner.run(data, "volume_breakout")


def test_run_rejects_too_little_history():
    closes = [100.0] * 50
    data = PriceData(symbol="X", bars=_bars(closes, closes), source="test")
    with pytest.raises(BadRequestError, match="K 棒"):
        runner.run(data, "trend_200ma")
