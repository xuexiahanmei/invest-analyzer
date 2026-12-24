"""What a scheduled job can do.

run() blocks until the work is done and returns one line for the run log. It
raises an AppError carrying the reason when the work failed, even where the
underlying service stores its failure instead of raising.
"""
from __future__ import annotations

from app.exceptions import AppError, UpstreamError
from app.schemas.schedule import (
    AnalysisTask,
    PortfolioRefreshTask,
    ScorecardRefreshTask,
    Task,
    TradePlanTask,
    VcpScanTask,
)
from app.services import analysis_service, plan_outcome_service, portfolio_service, trade_plan_service
from app.services.scan import scan_service

_DIRECTION_LABELS = {"bullish": "看多", "bearish": "看空", "neutral": "觀望"}
_EXIT_LABELS = {"invalid": "停損", "target": "停利"}  # the exits a price refresh can cause


def validate(task: Task) -> None:
    """Reject a task that could never work (unknown strategy, data source without a key, ...)."""
    match task:
        case AnalysisTask():
            analysis_service.validate(
                task.market, task.strategy, task.model, task.symbols, task.interval,
                task.data_source, task.indicators,
            )
        case TradePlanTask():
            for symbol in task.symbols:
                _plan_request(task, symbol)


def run(task: Task, trigger: str) -> str:
    """Do the work now. `trigger` is stored with an analysis: manual | schedule | event."""
    match task:
        case AnalysisTask():
            return _analyze(task, trigger)
        case TradePlanTask():
            return _make_trade_plans(task)
        case PortfolioRefreshTask():
            return _refresh_portfolio()
        case ScorecardRefreshTask():
            return _refresh_scorecard()
        case VcpScanTask():
            return _scan_vcp()


def _analyze(task: AnalysisTask, trigger: str) -> str:
    result = analysis_service.run_blocking(
        market=task.market, strategy=task.strategy, model=task.model, symbols=task.symbols,
        interval=task.interval, trigger=trigger, data_source=task.data_source,
        indicators=task.indicators,
    )
    if result.status != "succeeded":
        raise UpstreamError(result.error or "分析失敗")
    return f"分析 #{result.id} 完成"


def _plan_request(task: TradePlanTask, symbol: str) -> trade_plan_service.PlanRequest:
    return trade_plan_service.validate(
        symbol, task.interval, task.strategy, model=task.model, data_source=task.data_source
    )


def _make_trade_plans(task: TradePlanTask) -> str:
    """One plan after another. A failing symbol doesn't stop the rest, but the run counts as failed."""
    outcomes: list[str] = []
    all_succeeded = True
    for symbol in task.symbols:
        try:
            result = trade_plan_service.run_blocking(_plan_request(task, symbol))
            if result.plan is None:
                raise UpstreamError(result.error or "沒有產生計畫")
            outcomes.append(f"{symbol} {_DIRECTION_LABELS[result.plan.direction]}")
        except AppError as e:
            all_succeeded = False
            outcomes.append(f"{symbol} 失敗({e.message})")
    summary = "、".join(outcomes)
    if not all_succeeded:
        raise UpstreamError(summary)
    return summary


def _refresh_portfolio() -> str:
    were_open = {p["id"] for p in portfolio_service.snapshot()["positions"] if p["status"] == "open"}
    result = portfolio_service.refresh()
    held = [p for p in result["positions"] if p["id"] in were_open]
    missing = result["missing_symbols"]
    if held and all(p["symbol"] in missing for p in held):
        raise UpstreamError("抓不到任何持倉的行情")

    summary = f"更新 {len(held)} 筆持倉"
    exits = [f"{p['symbol']} {_EXIT_LABELS[p['exit_reason']]}" for p in held if p["exit_reason"] in _EXIT_LABELS]
    if exits:
        summary += f",出場:{'、'.join(exits)}"
    if missing:
        summary += f",抓不到行情:{'、'.join(missing)}"
    return summary


def _refresh_scorecard() -> str:
    result = plan_outcome_service.refresh()
    stats = result["overall"]
    summary = f"共 {stats['plans']} 份計畫,進行中 {stats['open']}、已結束 {stats['closed']}"
    missing = sorted({failure["symbol"] for failure in result["fetch_failures"]})
    if missing:
        summary += f",抓不到 K 線:{'、'.join(missing)}"
    return summary


def _scan_vcp() -> str:
    scan = scan_service.run_blocking()
    if scan.status != "succeeded":
        raise UpstreamError(scan.error or "掃描失敗")
    report = scan_service.report()
    broke_out = sum(candidate.day == report.as_of for candidate in report.breakouts)
    return f"{report.as_of} 收盤:突破 {broke_out} 檔、等待突破 {len(report.setups)} 檔"
