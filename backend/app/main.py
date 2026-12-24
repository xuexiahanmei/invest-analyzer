"""FastAPI application factory and entrypoint."""
from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routers import api_router
from app.core import scheduler
from app.exceptions import register_exception_handlers
from app.repositories import (
    analysis_repository,
    portfolio_repository,
    scan_repository,
    schedule_repository,
    trade_plan_repository,
)
from app.services.schedule import schedule_service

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
    scan_repository.init_db()
    schedule_service.init()
    for what, repository in (
        ("analyses", analysis_repository),
        ("trade plans", trade_plan_repository),
        ("scans", scan_repository),
        ("scheduled runs", schedule_repository),
    ):
        stale = repository.fail_stale_running()
        if stale > 0:
            log.info("Marked %d stale 'running' %s as failed on startup", stale, what)
    scheduler.start()
    yield
    scheduler.stop()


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
