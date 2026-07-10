"""Aggregate API router (mounted under /api)."""
from fastapi import APIRouter

from app.api.routers import analysis, jobs, meta, portfolio

api_router = APIRouter()
api_router.include_router(meta.router, tags=["meta"])
api_router.include_router(analysis.router, tags=["analysis"])
api_router.include_router(jobs.router, tags=["jobs"])
api_router.include_router(portfolio.router, tags=["portfolio"])
