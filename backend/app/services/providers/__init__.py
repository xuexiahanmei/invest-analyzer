"""Provider registry: name -> Provider instance, plus lookup helpers.

market_service and analysis_service only depend on this module (never a
concrete provider module directly), so adding a new backend just means
adding one entry to PROVIDERS below.
"""
from __future__ import annotations

from app.services.providers.alpaca_provider import AlpacaProvider
from app.services.providers.base import Provider
from app.services.providers.finmind_provider import FinMindProvider
from app.services.providers.fmp_provider import FMPProvider
from app.services.providers.yfinance_provider import YFinanceProvider

PROVIDERS: dict[str, Provider] = {
    p.name: p for p in (YFinanceProvider(), AlpacaProvider(), FMPProvider(), FinMindProvider())
}


def get_provider(name: str) -> Provider | None:
    """Look up a provider by name; returns None for an unknown name.

    Callers that need a 400 (not a KeyError) on an unknown provider check
    for None themselves -- see analysis_service.resolve_provider.
    """
    return PROVIDERS.get(name)


def providers_info() -> list[dict]:
    """Serializable summary for GET /api/ (RootInfo.data_providers)."""
    return [
        {
            "name": p.name,
            "label": p.label,
            "ready": p.is_ready(),
            "markets": sorted(p.supported_markets),
            "intervals": sorted(p.supported_intervals),
        }
        for p in PROVIDERS.values()
    ]
