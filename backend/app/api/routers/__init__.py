"""Aggregate API router (mounted under /api)."""
from fastapi import APIRouter

from app.api.routers import analysis, backtest, jobs, market, meta, portfolio, scan, trade_plan

api_router = APIRouter()
api_router.include_router(meta.router, tags=["meta"])
api_router.include_router(analysis.router, tags=["analysis"])
api_router.include_router(jobs.router, tags=["jobs"])
api_router.include_router(portfolio.router, tags=["portfolio"])
api_router.include_router(backtest.router, tags=["backtest"])
api_router.include_router(market.router, tags=["market"])
api_router.include_router(trade_plan.router, tags=["trade-plan"])
api_router.include_router(scan.router, tags=["scan"])
