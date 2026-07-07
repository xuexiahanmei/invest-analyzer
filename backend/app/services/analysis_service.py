"""Analysis orchestration: fetch data -> load strategy -> call AI -> persist.

Shared by the REST API and the scheduler.
"""
from __future__ import annotations

from app.core.config import get_settings, get_watchlist
from app.exceptions import BadRequestError, NotFoundError
from app.repositories import analysis_repository
from app.schemas.response import AnalysisResponse
from app.services import ai_service, market_service, strategy_service


def _build_user_prompt(market: str, brief: str) -> str:
    label = market_service.MARKET_LABELS.get(market, market)
    return (
        f"以下是{label}的最新市場數據。請『只根據這些數據』進行分析,"
        "不要使用你記憶中的任何價格或數字;若數據不足以判斷,請直接說明。\n\n"
        f"{brief}\n\n"
        "請依照你被賦予的策略角色,輸出分析結論。"
    )


def perform_analysis(
    market: str,
    strategy: str,
    model: str | None = None,
    symbols: list[str] | None = None,
    lookback_days: int = 120,
    interval: str = "1d",
    trigger: str = "manual",
) -> AnalysisResponse:
    symbols = symbols or get_watchlist().get(market, [])
    if not symbols:
        raise BadRequestError(f"market='{market}' 沒有可分析的標的(請在 config/watchlist.yaml 設定)")

    settings = get_settings()
    model = model or settings.default_model
    if model not in settings.allowed_models:
        raise BadRequestError(
            f"model '{model}' 不在允許清單:{', '.join(settings.allowed_models)}"
        )

    # Validate the strategy before the (slow) market-data fetch.
    try:
        system_prompt_file = strategy_service.strategy_path(strategy)
    except FileNotFoundError as e:
        raise NotFoundError(str(e)) from e

    brief = market_service.build_market_brief(market, symbols, lookback_days, interval)

    res = ai_service.analyze(system_prompt_file, _build_user_prompt(market, brief), model)

    new_id = analysis_repository.save(
        market=market,
        symbols=symbols,
        strategy=strategy,
        model=res["model"],
        result=res["result"],
        cost_usd=res.get("cost_usd"),
        trigger=trigger,
    )
    return AnalysisResponse(
        id=new_id,
        market=market,
        strategy=strategy,
        symbols=symbols,
        model=res["model"],
        cost_usd=res.get("cost_usd"),
        trigger=trigger,
        result=res["result"],
    )
