"""Render backtest results as Markdown text (readable in a terminal, savable as .md)."""
from __future__ import annotations

from app.services.backtest.metrics import MIN_TRADES_FOR_CI, EquityStats
from app.services.backtest.runner import BacktestResult

FEW_TRADES = 30  # below this, say plainly that the sample is small


def _pct(value: float | None, signed: bool = True) -> str:
    if value is None:
        return "—"
    value = round(value, 1) or 0.0  # avoid printing "-0.0%"
    return f"{value:+,.1f}%" if signed else f"{value:,.1f}%"


def _num(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _performance_table(strategy: EquityStats, benchmark: EquityStats) -> str:
    rows = [
        ["總報酬", _pct(strategy.total_return_pct), _pct(benchmark.total_return_pct)],
        ["年化報酬", _pct(strategy.cagr_pct), _pct(benchmark.cagr_pct)],
        ["最大回撤", _pct(strategy.max_drawdown_pct), _pct(benchmark.max_drawdown_pct)],
        ["年化波動率", _pct(strategy.volatility_pct, False), _pct(benchmark.volatility_pct, False)],
        ["夏普值(無風險利率 0)", _num(strategy.sharpe), _num(benchmark.sharpe)],
        ["在場時間", _pct(strategy.exposure_pct, False), _pct(benchmark.exposure_pct, False)],
    ]
    return _table(["指標", "策略", "買進持有"], rows)


def _trade_table(result: BacktestResult) -> str:
    s = result.trade_stats
    count = f"{s.count}" + (f"(含 {s.open_count} 筆未平倉)" if s.open_count else "")
    if s.expectancy_ci is not None:
        low, high = s.expectancy_ci
        expectancy = f"{_pct(s.expectancy_pct)}(95% 信賴區間 {_pct(low)} ~ {_pct(high)})"
    else:
        expectancy = _pct(s.expectancy_pct)
    avg_days = "—" if s.avg_days_held is None else f"{s.avg_days_held:.0f} 天"
    rows = [
        ["交易筆數", count],
        ["勝率", _pct(s.win_rate_pct, False)],
        ["平均賺 / 平均賠", f"{_pct(s.avg_win_pct)} / {_pct(s.avg_loss_pct)}"],
        ["賺賠比(平均賺 ÷ 平均賠)", _num(s.payoff_ratio)],
        ["每筆期望值(扣成本)", expectancy],
        ["獲利因子(總賺 ÷ 總賠)", _num(s.profit_factor)],
        ["平均持有", avg_days],
    ]
    return _table(["項目", "數值"], rows)


def interpretation(result: BacktestResult) -> list[str]:
    """Plain-language reading of the numbers, so win rate is never read alone."""
    s = result.trade_stats
    lines: list[str] = []

    if s.count == 0:
        return ["區間內沒有任何交易,無法評估。"]

    if s.win_rate_pct is not None and s.expectancy_pct is not None:
        win = s.win_rate_pct
        if s.avg_win_pct is not None and s.avg_loss_pct is not None:
            formula = (
                f"每筆期望值 = 勝率 × 平均賺 + 敗率 × 平均賠 = "
                f"{win:.0f}% × {_pct(s.avg_win_pct)} + {100 - win:.0f}% × {_pct(s.avg_loss_pct)}"
                f" = {_pct(s.expectancy_pct)}"
            )
        else:  # all wins or all losses
            formula = f"每筆期望值 {_pct(s.expectancy_pct)}(勝率 {win:.0f}%)"
        if win < 50 and s.expectancy_pct > 0:
            formula += ":勝率不到一半,靠「賺大賠小」獲利。"
        elif win >= 50 and s.expectancy_pct <= 0:
            formula += ":勝率過半,但賠的時候賠太多,整體仍虧損。"
        lines.append(formula)

    if s.expectancy_ci is None:
        lines.append(f"交易不到 {MIN_TRADES_FOR_CI} 筆,不計算信賴區間;這麼少的筆數看不出是實力還是運氣。")
    else:
        low, high = s.expectancy_ci
        if low > 0:
            lines.append("期望值的信賴區間下限 > 0:以這段歷史來看,正期望值不太像純運氣。")
        elif high < 0:
            lines.append("期望值的信賴區間上限 < 0:這段歷史上穩定虧錢。")
        else:
            lines.append(f"期望值的信賴區間包含 0:{s.count} 筆交易還不足以排除運氣。")
    if s.count < FEW_TRADES:
        lines.append(f"只有 {s.count} 筆交易(< {FEW_TRADES}),任何統計都要打折看。")

    strat, bench = result.strategy_stats, result.benchmark_stats
    if strat.cagr_pct is not None and bench.cagr_pct is not None:
        gap = strat.cagr_pct - bench.cagr_pct
        dd_gap = strat.max_drawdown_pct - bench.max_drawdown_pct
        lines.append(
            f"和買進持有比:年化報酬{'高' if gap >= 0 else '低'} {abs(gap):.1f} 個百分點,"
            f"最大回撤{'淺' if dd_gap >= 0 else '深'} {abs(dd_gap):.1f} 個百分點。"
        )
        if gap < 0 and s.expectancy_pct is not None and s.expectancy_pct > 0:
            lines.append(
                f"每筆賺錢不等於贏大盤:策略有 {100 - strat.exposure_pct:.0f}% 的時間空手,"
                "空手期間錯過的漲幅不會出現在交易統計裡。"
            )

    lines.append("回測是歷史,不保證未來;若參數是看著同一段資料調出來的,數字會偏樂觀。")
    return lines


def _yearly_table(result: BacktestResult) -> str:
    rows = [
        [str(year), _pct(row["strategy"]), _pct(row["benchmark"])]
        for year, row in result.yearly.iterrows()
    ]
    return _table(["年度", "策略", "買進持有"], rows)


def _trades_list(result: BacktestResult) -> str:
    rows = [
        [
            str(i),
            f"{t.entry_date:%Y-%m-%d}",
            f"{t.entry_price:,.2f}",
            f"{t.exit_date:%Y-%m-%d}" + ("(未平倉)" if t.is_open else ""),
            f"{t.exit_price:,.2f}",
            _pct(t.return_pct),
            str(t.days_held),
        ]
        for i, t in enumerate(result.trades, start=1)
    ]
    return _table(["#", "進場日", "進場價", "出場日", "出場價", "報酬(扣成本)", "持有天數"], rows)


def format_report(result: BacktestResult, show_trades: bool = False) -> str:
    years = (result.end - result.start).days / 365.25
    header = [
        f"# 回測報告:{result.symbol} × {result.strategy.name}({result.strategy.label})",
        "",
        f"- 規則:{result.strategy.description}",
        f"- 區間:{result.start:%Y-%m-%d} ~ {result.end:%Y-%m-%d}({years:.1f} 年)",
        f"- 資料:{result.source} | 成本:每邊 {result.cost * 100:.2f}% | 成交:收盤出訊號,次一根開盤成交",
    ]
    header += [f"- 註記:{note}" for note in result.notes]
    header += [f"- ⚠ 資料警告:{warning}" for warning in result.warnings]

    sections = [
        "\n".join(header),
        "## 績效:策略 vs 買進持有\n\n" + _performance_table(result.strategy_stats, result.benchmark_stats),
        "## 交易統計\n\n" + _trade_table(result),
        "## 怎麼解讀\n\n" + "\n".join(f"- {line}" for line in interpretation(result)),
        "## 逐年報酬(首尾年度可能不完整)\n\n" + _yearly_table(result),
    ]
    if show_trades:
        sections.append("## 交易明細\n\n" + _trades_list(result))
    return "\n\n".join(sections) + "\n"


def format_summary(results: list[BacktestResult]) -> str:
    """One row per (symbol, strategy), for comparing several backtests at a glance."""
    rows = [
        [
            r.symbol + (" ⚠" if r.warnings else ""),
            r.strategy.name,
            f"{r.start:%Y-%m} ~ {r.end:%Y-%m}",
            _pct(r.strategy_stats.cagr_pct),
            _pct(r.benchmark_stats.cagr_pct),
            _pct(r.strategy_stats.max_drawdown_pct),
            _pct(r.benchmark_stats.max_drawdown_pct),
            _pct(r.strategy_stats.exposure_pct, False),
            str(r.trade_stats.count),
            _pct(r.trade_stats.win_rate_pct, False),
            _pct(r.trade_stats.expectancy_pct),
        ]
        for r in results
    ]
    header = ["標的", "策略", "區間", "策略年化", "持有年化", "策略回撤", "持有回撤",
              "在場時間", "筆數", "勝率", "每筆期望值"]
    note = "同一標的的各策略用同一段區間;「持有」是同期買進持有。"
    if any(r.warnings for r in results):
        note += "⚠ 表示資料有異常(見該檔報告的資料警告),數字請保守看待。"
    return "# 總覽\n\n" + _table(header, rows) + "\n\n" + note + "\n"
