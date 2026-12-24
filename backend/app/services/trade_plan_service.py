"""AI trade plan for one symbol: direction, entry, stop loss, two targets,
key levels and the reasoning behind them.

The flow mirrors analysis_service (validate -> 'running' row -> background
thread -> finish / fail; the client polls GET /api/trade-plans/{id}), but the
model answers through `claude -p --json-schema` so the page gets fields it can
draw on a chart instead of a markdown report.

Anti-hallucination: the model only sees the computed brief, and risk % and
reward:risk are computed here from the returned prices -- never taken from the
model -- together with sanity checks on the plan's geometry.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from app.exceptions import NotFoundError, UpstreamError
from app.models.trade_plan import TradePlanRecord
from app.repositories import trade_plan_repository
from app.schemas.response import (
    PlanOutcomeOut,
    TradePlan,
    TradePlanListItem,
    TradePlanMetrics,
    TradePlanResponse,
)
from app.services import (
    ai_service,
    analysis_service,
    chart_service,
    market_context,
    market_service,
    strategy_service,
    timeframes,
)
from app.services.indicators import _fmt
from app.services.providers.base import Provider

log = logging.getLogger("invest.trade_plan_service")

# The brief behind a plan: trend, momentum, volatility (for stop distance),
# swing points (for structure-based levels) and volume.
PLAN_INDICATORS = ["sma", "sma200", "rsi", "range60", "macd", "bollinger", "atr", "swings", "volume"]

# Passed to the CLI, which validates the answer against it.
PLAN_SCHEMA = TradePlan.model_json_schema()

# A market-entry plan should enter near the latest close; a bigger gap is flagged.
MARKET_ENTRY_TOLERANCE = 0.02

_PLAN_INSTRUCTIONS = """\
請依你被賦予的策略方法判斷,但這次不要用角色設定裡的 Markdown 格式,改依下列欄位回答:
- direction:bullish(看多)/ bearish(看空)/ neutral(觀望)。沒有符合策略的進場條件就選 neutral,不要硬做。
- entry_type:market(在最新收盤價 {last_close} 附近直接進場,entry 填這個價)/ limit(等價格回到 entry 再進場)/ none(觀望時)。
- entry、stop_loss、take_profit_1、take_profit_2:價格。看多時 stop_loss < entry < take_profit_1 < take_profit_2;看空時方向相反。觀望時四個都填 null;只有一個目標時 take_profit_2 填 null。
- stop_loss 放在讓判斷失效的結構價位外側(例如轉折低點下方,或距進場 1–2 倍 ATR),不要放在正常波動的範圍內。
- confidence:low / medium / high。
- key_levels:1–4 個值得在圖上標出的支撐或壓力,label 用 2–8 個字的繁體中文(例:關鍵壓力、跌破的前低)。
- reasons:3 條為主(最多 5 條)結構理由,每條一句繁體中文,具體引用上面的數據。
- invalidation:一句繁體中文,說明什麼情況代表這個計畫失效。
- summary:一句繁體中文的總結。"""


@dataclass(frozen=True)
class PlanRequest:
    """A validated trade-plan request, ready to run."""

    symbol: str
    market: str
    interval: str
    strategy: str
    model: str
    provider: Provider
    system_prompt_file: Path


def validate(
    symbol: str,
    interval: str,
    strategy: str,
    model: str | None = None,
    data_source: str | None = None,
    market: str | None = None,
) -> PlanRequest:
    """Check a request and fill in its defaults, without creating anything.

    A bad request (unknown model / strategy / data source, unsupported
    timeframe) raises here, so it leaves no row behind.
    """
    symbol = chart_service.normalize_symbol(symbol)
    market = chart_service.resolve_market(symbol, market)
    model = analysis_service.resolve_model(model)
    provider = analysis_service.resolve_provider(data_source, market, interval)
    try:
        system_prompt_file = strategy_service.strategy_path(strategy)
    except FileNotFoundError as e:
        raise NotFoundError(str(e)) from e
    return PlanRequest(symbol, market, interval, strategy, model, provider, system_prompt_file)


def start(request: PlanRequest) -> TradePlanResponse:
    """Create a 'running' row, then build the plan in the background."""
    plan_id = _create_running(request)
    response = get(plan_id)  # read before the thread starts, so it always says 'running'
    threading.Thread(target=_execute, args=(plan_id, request), daemon=True).start()
    return response


def run_blocking(request: PlanRequest) -> TradePlanResponse:
    """Build the plan and return it finished (used by the scheduler)."""
    plan_id = _create_running(request)
    _execute(plan_id, request)
    return get(plan_id)


def _create_running(request: PlanRequest) -> int:
    return trade_plan_repository.create_running(
        symbol=request.symbol, market=request.market, interval=request.interval,
        strategy=request.strategy, model=request.model, data_source=request.provider.name,
    )


def get(plan_id: int) -> TradePlanResponse:
    record = trade_plan_repository.get(plan_id)
    if record is None:
        raise NotFoundError("找不到該交易計畫")
    return _to_response(record)


def list_recent(symbol: str | None = None, limit: int = 30) -> list[TradePlanListItem]:
    symbol = chart_service.normalize_symbol(symbol) if symbol else None
    return [TradePlanListItem(**row) for row in trade_plan_repository.list_recent(symbol, limit)]


def compute_metrics(plan: TradePlan, last_close: float | None) -> TradePlanMetrics:
    """Risk %, reward:risk and geometry warnings, from the plan's prices alone.

    Reward:risk is measured to the furthest valid target (TP2 when it is
    valid), which is how a plan with a first target at 1R still shows its
    full payoff.
    """
    if plan.direction == "neutral":
        return TradePlanMetrics(warnings=[])
    if plan.entry is None or plan.stop_loss is None:
        return TradePlanMetrics(warnings=["計畫缺少進場價或停損價,無法計算風險"])

    # side = +1 long / -1 short, so "in the trade's favor" is always positive.
    side = 1 if plan.direction == "bullish" else -1
    stop_side, target_side = ("低於", "高於") if side == 1 else ("高於", "低於")
    risk = (plan.entry - plan.stop_loss) * side
    if risk <= 0:
        return TradePlanMetrics(
            warnings=[f"停損價應{stop_side}進場價,這份計畫的停損放錯邊,無法計算風險報酬"]
        )

    warnings: list[str] = []
    if plan.entry_type == "market" and last_close:
        gap = abs(plan.entry / last_close - 1)
        if gap > MARKET_ENTRY_TOLERANCE:
            warnings.append(
                f"市價進場價 {_fmt(plan.entry)} 與最新收盤 {_fmt(last_close)} 相差 {gap * 100:.1f}%"
            )

    ratios: dict[str, float] = {}
    for name, target in (("停利 1", plan.take_profit_1), ("停利 2", plan.take_profit_2)):
        if target is None:
            continue
        reward = (target - plan.entry) * side
        if reward > 0:
            ratios[name] = reward / risk
        else:
            warnings.append(f"{name} 應{target_side}進場價,已略過")

    if len(ratios) == 2 and ratios["停利 2"] < ratios["停利 1"]:
        warnings.append("停利 2 比停利 1 更靠近進場價")

    reward_risk = max(ratios.values()) if ratios else None
    if reward_risk is None:
        warnings.append("計畫沒有有效的停利價")
    elif reward_risk < 1:
        warnings.append(f"報酬風險比 {reward_risk:.2f}:1 低於 1:1")

    tp1_ratio = ratios.get("停利 1")
    return TradePlanMetrics(
        risk_pct=round(risk / plan.entry * 100, 2),
        reward_risk=round(reward_risk, 2) if reward_risk is not None else None,
        reward_risk_tp1=round(tp1_ratio, 2) if tp1_ratio is not None else None,
        warnings=warnings,
    )


def build_prompt(symbol: str, market: str, interval: str, source: str, df: pd.DataFrame) -> str:
    label = market_service.MARKET_LABELS.get(market, market)
    as_of = chart_service.bar_label(df.index[-1], interval)
    context = market_context.symbol_lines(symbol, market)
    brief = market_service.summarize_symbol(symbol, df, PLAN_INDICATORS, context)
    last_close = _fmt(df["Close"].iloc[-1])
    return (
        f"以下是 {symbol}({label})的{timeframes.LABELS[interval]}K 數據"
        f"(來源={source},共 {len(df)} 根,最後一根 {as_of})。\n"
        "請『只根據這些數據』擬定交易計畫,不要使用你記憶中的任何價格、數字或新聞;"
        "每個價位都要能從數據推得(均線、轉折高低點、近期高低、ATR 倍數等)。"
        "數據不足以判斷時,direction 填 neutral。"
        "最後一根 K 棒可能還沒收完,它的成交量偏小不代表量縮。"
        "下次財報日、籌碼與總經事件請列入風險考量,沒列出的事件不要自行補充。\n\n"
        f"{brief}\n"
        f"{market_context.macro_section(market)}\n\n"
        f"{_PLAN_INSTRUCTIONS.format(last_close=last_close)}"
    )


def _execute(plan_id: int, request: PlanRequest) -> None:
    """Fetch bars, ask the model, store the plan. Errors are stored, never raised:
    on the background thread there is no caller left to catch them."""
    symbol, market, interval, provider = request.symbol, request.market, request.interval, request.provider
    try:
        df = chart_service.load_bars(symbol, market, interval, provider)
        prompt = build_prompt(symbol, market, interval, provider.name, df)
        res = ai_service.analyze(
            request.system_prompt_file, prompt, request.model, json_schema=PLAN_SCHEMA
        )
        plan = _parse_plan(res.get("structured"))
        trade_plan_repository.finish(
            plan_id,
            direction=plan.direction,
            plan_json=plan.model_dump_json(),
            last_close=float(df["Close"].iloc[-1]),
            as_of=chart_service.bar_label(df.index[-1], interval),
            cost_usd=res.get("cost_usd"),
        )
    except Exception as e:  # noqa: BLE001
        log.exception("Trade plan %s failed: %s", plan_id, e)
        trade_plan_repository.fail(plan_id, str(e))


def _parse_plan(structured: object) -> TradePlan:
    if structured is None:
        raise UpstreamError("AI 沒有回傳結構化的交易計畫,請再試一次")
    try:
        return TradePlan.model_validate(structured)
    except ValidationError as e:
        raise UpstreamError(f"AI 回傳的交易計畫格式不符({e.error_count()} 個欄位有誤),請再試一次") from e


def _to_response(record: TradePlanRecord) -> TradePlanResponse:
    plan = TradePlan.model_validate_json(record.plan_json) if record.plan_json else None
    outcome = trade_plan_repository.get_outcome(record.id)
    return TradePlanResponse(
        id=record.id,
        created_at=record.created_at,
        symbol=record.symbol,
        market=record.market,
        interval=record.interval,
        strategy=record.strategy,
        model=record.model,
        data_source=record.data_source,
        status=record.status,
        error=record.error,
        cost_usd=record.cost_usd,
        last_close=record.last_close,
        as_of=record.as_of,
        plan=plan,
        metrics=compute_metrics(plan, record.last_close) if plan else None,
        outcome=PlanOutcomeOut(**asdict(outcome)) if outcome else None,
    )
