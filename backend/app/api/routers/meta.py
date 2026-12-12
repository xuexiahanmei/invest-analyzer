"""Meta endpoints: root info, strategy list, watchlist."""
from __future__ import annotations

from fastapi import APIRouter

from app import __version__
from app.core.config import get_settings, get_watchlist
from app.schemas.common import ApiResponse
from app.schemas.response import DataProviderInfo, IndicatorInfo, RootInfo, StrategyList
from app.services import strategy_service
from app.services.indicators import indicators_info
from app.services.providers import providers_info

router = APIRouter()


@router.get("/")
def root() -> ApiResponse[RootInfo]:
    settings = get_settings()
    info = RootInfo(
        app="invest-analyzer",
        version=__version__,
        default_model=settings.default_model,
        allowed_models=settings.allowed_models,
        strategies=strategy_service.list_strategies(),
        markets=list(get_watchlist().keys()),
        data_providers=[DataProviderInfo(**p) for p in providers_info()],
        default_data_provider=settings.data_provider,
        indicators=[IndicatorInfo(**i) for i in indicators_info()],
    )
    return ApiResponse.ok(info)


@router.get("/strategies")
def strategies() -> ApiResponse[StrategyList]:
    return ApiResponse.ok(StrategyList(strategies=strategy_service.list_strategies()))


@router.get("/watchlist")
def watchlist() -> ApiResponse[dict]:
    return ApiResponse.ok(get_watchlist())
