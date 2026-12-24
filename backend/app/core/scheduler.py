"""Background scheduler: a clock that starts due jobs while the backend is running.

Everything about the jobs themselves (times, catching up, the run log) lives in
schedule_service and the database; this module only keeps ticking.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from app.services.schedule import schedule_service

log = logging.getLogger("invest.scheduler")

TICK_SECONDS = 20

_stopping = threading.Event()


def start() -> None:
    _stopping.clear()
    threading.Thread(target=_loop, name="scheduler", daemon=True).start()


def stop() -> None:
    _stopping.set()


def _loop() -> None:
    while not _stopping.is_set():
        try:
            schedule_service.run_due(datetime.now(timezone.utc))
        except Exception:  # noqa: BLE001 -- e.g. a locked database; the next tick tries again
            log.exception("Scheduler tick failed")
        _stopping.wait(TICK_SECONDS)
