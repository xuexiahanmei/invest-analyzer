"""Analysis orchestration: fetch data -> load strategy -> call AI -> persist.

Shared by the REST API and the scheduler.

The REST path (start_analysis) is asynchronous: it validates the request,
inserts a 'running' row, then hands the slow work (market fetch + AI call)
off to a daemon thread so the HTTP response returns immediately (202). The
client polls GET /api/analyses/{id} until status is no longer 'running'.

The scheduler has no HTTP caller to poll, so it uses run_blocking instead,
which performs the same validation but executes synchronously and returns
the finished record.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from app.core.config import get_settings, get_watchlist
from app.exceptions import BadRequestError, NotFoundError
from app.repositories import analysis_repository
from app.schemas.response import AnalysisResponse
from app.services import ai_service, indicators, market_service, providers, strategy_service
from app.services.providers.base import Provider
from app.services.timeframes import LOOKBACK_DAYS

log = logging.getLogger("invest.analysis_service")

# Data-source name -> which .env field(s) to point the user at when is_ready()
# is False. yfinance never appears here since it's always ready.
_MISSING_KEY_HINT = {
    "alpaca": "請在 .env 設定 ALPACA_API_KEY 與 ALPACA_SECRET_KEY",
    "fmp": "請在 .env 設定 FMP_API_KEY",
}


def _build_user_prompt(market: str, brief: str) -> str:
    label = market_service.MARKET_LABELS.get(market, market)
    return (
        f"以下是{label}的最新市場數據。請『只根據這些數據』進行分析,"
        "不要使用你記憶中的任何價格或數字;若數據不足以判斷,請直接說明。"
        "數據若列出財報日、籌碼或總經事件,請一併考慮;沒列出的事件不要自行補充。\n\n"
        f"{brief}\n\n"
        "請依照你被賦予的策略角色,輸出分析結論。"
    )


def resolve_model(model: str | None) -> str:
    """Default to settings.default_model; reject anything outside allowed_models."""
    settings = get_settings()
    model = model or settings.default_model
    if model not in settings.allowed_models:
        raise BadRequestError(
            f"model '{model}' 不在允許清單:{', '.join(settings.allowed_models)}"
        )
    return model


def resolve_provider(data_source: str | None, market: str, interval: str) -> Provider:
    """Resolve and validate the data provider for a request.

    Checked in this order (also asserted by tests): unknown name, not ready
    (missing API key), unsupported market, unsupported interval. Each
    failure raises BadRequestError with a message naming the concrete fix,
    so a bad request never gets as far as creating a DB row. Shared with
    the trade-plan and chart services.
    """
    name = data_source or get_settings().data_provider
    provider = providers.get_provider(name)
    if provider is None:
        available = ", ".join(sorted(providers.PROVIDERS))
        raise BadRequestError(f"未知的資料來源 '{name}'。可用來源:{available}")

    if not provider.is_ready():
        hint = _MISSING_KEY_HINT.get(provider.name, "請檢查 .env 對應設定")
        raise BadRequestError(f"資料來源 '{provider.name}' 尚未設定金鑰,{hint}")

    if market not in provider.supported_markets:
        supported = ", ".join(sorted(provider.supported_markets))
        raise BadRequestError(
            f"資料來源 '{provider.name}' 不支援市場 '{market}'。支援市場:{supported}"
        )

    if interval not in provider.supported_intervals:
        supported = ", ".join(sorted(provider.supported_intervals))
        raise BadRequestError(
            f"資料來源 '{provider.name}' 不支援 interval '{interval}'。支援值:{supported}"
        )

    return provider


def validate(
    market: str,
    strategy: str,
    model: str | None,
    symbols: list[str] | None,
    interval: str,
    data_source: str | None = None,
    selected_indicators: list[str] | None = None,
) -> tuple[list[str], str, Path, Provider]:
    """Validate a would-be analysis request before any DB row is created.

    Shared by start_analysis, run_blocking and schedule_service (which checks a
    job when it is saved), so every entry point rejects bad requests (unknown
    model, unknown strategy, no symbols, bad data source, unknown indicator)
    with the exact same 400/404 behavior, before touching the (slow)
    market-data fetch.
    """
    symbols = symbols or get_watchlist().get(market, [])
    if not symbols:
        raise BadRequestError(f"market='{market}' 沒有可分析的標的(請在 config/watchlist.yaml 設定)")

    model = resolve_model(model)
    provider = resolve_provider(data_source, market, interval)

    # Unknown indicator names fail fast here; resolve() carries the message
    # (unknown names + available list) that reaches the client as a 400.
    try:
        indicators.resolve(selected_indicators)
    except ValueError as e:
        raise BadRequestError(str(e)) from e

    # Validate the strategy before the (slow) market-data fetch.
    try:
        system_prompt_file = strategy_service.strategy_path(strategy)
    except FileNotFoundError as e:
        raise NotFoundError(str(e)) from e

    return symbols, model, system_prompt_file, provider


def _execute(
    analysis_id: int,
    market: str,
    symbols: list[str],
    system_prompt_file: Path,
    model: str,
    lookback_days: int | None,
    interval: str,
    provider: Provider,
    selected_indicators: list[str] | None = None,
) -> None:
    """Run the market fetch + AI call, then persist success or failure.

    Used both from a background thread (start_analysis) and inline
    (run_blocking). Exceptions are always caught and stored via fail() rather
    than re-raised: on the background-thread path there is no caller left to
    catch them, so letting one escape would just be silently lost.
    """
    try:
        brief = market_service.build_market_brief(
            market, symbols, lookback_days or LOOKBACK_DAYS[interval], interval, provider=provider,
            selected_indicators=selected_indicators,
        )
        res = ai_service.analyze(system_prompt_file, _build_user_prompt(market, brief), model)
        analysis_repository.finish(analysis_id, result=res["result"], cost_usd=res.get("cost_usd"))
    except Exception as e:  # noqa: BLE001
        log.exception("Analysis %s failed: %s", analysis_id, e)
        analysis_repository.fail(analysis_id, str(e))


def start_analysis(
    market: str,
    strategy: str,
    model: str | None = None,
    symbols: list[str] | None = None,
    lookback_days: int | None = None,
    interval: str = "1d",
    trigger: str = "manual",
    data_source: str | None = None,
    indicators: list[str] | None = None,
) -> AnalysisResponse:
    """Validate, create a 'running' row, then run the analysis in the background.

    Returns immediately with status='running' so the caller (the API) can
    respond with 202 without waiting for the AI call to finish.
    """
    symbols, model, system_prompt_file, provider = validate(
        market, strategy, model, symbols, interval, data_source, indicators
    )

    new_id = analysis_repository.create_running(
        market=market, symbols=symbols, strategy=strategy, model=model, trigger=trigger,
        data_source=provider.name,
    )

    thread = threading.Thread(
        target=_execute,
        args=(new_id, market, symbols, system_prompt_file, model, lookback_days, interval,
              provider, indicators),
        daemon=True,
    )
    thread.start()

    return AnalysisResponse(
        id=new_id,
        market=market,
        strategy=strategy,
        symbols=symbols,
        model=model,
        cost_usd=None,
        trigger=trigger,
        result="",
        status="running",
        error=None,
        data_source=provider.name,
    )


def run_blocking(
    market: str,
    strategy: str,
    model: str | None = None,
    symbols: list[str] | None = None,
    lookback_days: int | None = None,
    interval: str = "1d",
    trigger: str = "manual",
    data_source: str | None = None,
    indicators: list[str] | None = None,
) -> AnalysisResponse:
    """Same validation + persistence as start_analysis, but runs synchronously.

    Used by the scheduler, which has no HTTP caller to poll for a result and
    so needs to wait for completion before returning.
    """
    symbols, model, system_prompt_file, provider = validate(
        market, strategy, model, symbols, interval, data_source, indicators
    )

    new_id = analysis_repository.create_running(
        market=market, symbols=symbols, strategy=strategy, model=model, trigger=trigger,
        data_source=provider.name,
    )

    _execute(new_id, market, symbols, system_prompt_file, model, lookback_days, interval,
             provider, indicators)

    row = analysis_repository.get(new_id)
    return AnalysisResponse(
        id=row.id,
        market=row.market,
        strategy=row.strategy,
        symbols=[s.strip() for s in row.symbols.split(",") if s.strip()],
        model=row.model,
        cost_usd=row.cost_usd,
        trigger=row.trigger,
        result=row.result,
        status=row.status,
        error=row.error,
        data_source=row.data_source,
    )
