"""FastAPI application factory and entrypoint."""
from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routers import api_router
from app.core import scheduler as sched
from app.exceptions import register_exception_handlers
from app.repositories import analysis_repository, portfolio_repository, trade_plan_repository

# Force UTF-8 console on Windows so Chinese log messages don't crash.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("invest.main")


@asynccontextmanager
async def lifespan(_: FastAPI):
    analysis_repository.init_db()
    portfolio_repository.init_db()
    trade_plan_repository.init_db()
    stale_count = analysis_repository.fail_stale_running()
    if stale_count > 0:
        log.info("Marked %d stale 'running' analyses as failed on startup", stale_count)
    stale_plans = trade_plan_repository.fail_stale_running()
    if stale_plans > 0:
        log.info("Marked %d stale 'running' trade plans as failed on startup", stale_plans)
    sched.start()
    yield
    if sched.scheduler.running:
        sched.scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    app = FastAPI(title="invest-analyzer API", version=__version__, lifespan=lifespan)

    # Dev uses the Vite proxy (same-origin); CORS kept for direct API access.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api")
    return app


app = create_app()
