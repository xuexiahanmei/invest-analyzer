"""Runs the VCP screen: symbol list -> prices -> screen -> stored result.

A scan downloads two years of bars for every US common stock, which takes a few
minutes, so the API starts it in the background and the page polls report().
The scheduler uses run_blocking() instead. Only one scan runs at a time.
"""
from __future__ import annotations

import logging
import threading

from pydantic import TypeAdapter

from app.exceptions import AppError, BadRequestError
from app.models.scan import ScanRecord
from app.repositories import scan_repository
from app.schemas.response import ScanRun, VcpCandidate, VcpReport
from app.services.scan import universe, vcp

log = logging.getLogger("invest.scan_service")

# Every scan re-checks this many days for breakouts, so a day without a scan
# (or with a late bar from Yahoo) doesn't leave a hole in the record.
BREAKOUT_DAYS = 5
BREAKOUTS_SHOWN = 100

_CANDIDATES = TypeAdapter(list[VcpCandidate])


def start() -> VcpReport:
    """Start a scan in the background and return the report, now saying 'running'."""
    scan_id = _create_running()
    response = report()
    threading.Thread(target=_execute, args=(scan_id,), daemon=True).start()
    return response


def run_blocking() -> ScanRecord:
    """Scan now and return the finished run (used by the scheduler)."""
    scan_id = _create_running()
    _execute(scan_id)
    return scan_repository.get(scan_id)


def report() -> VcpReport:
    """The latest run's state, the last good watch list, and the breakout record."""
    latest = scan_repository.latest()
    good = scan_repository.latest_succeeded()
    return VcpReport(
        run=ScanRun(
            status=latest.status, progress=latest.progress, error=latest.error,
            created_at=latest.created_at,
        ) if latest else None,
        as_of=good.as_of if good else None,
        finished_at=good.finished_at if good else None,
        universe_size=good.universe_size if good else None,
        setups=_CANDIDATES.validate_json(good.setups_json) if good else [],
        breakouts=[
            VcpCandidate.model_validate_json(row)
            for row in scan_repository.list_breakouts(BREAKOUTS_SHOWN)
        ],
    )


def _create_running() -> int:
    scan_id = scan_repository.create_running()
    if scan_id is None:
        raise BadRequestError("掃描正在進行中,請等它跑完")
    return scan_id


def _execute(scan_id: int) -> None:
    """Run one scan and store the outcome. Errors are stored, never raised: on the
    background thread there is no caller left to catch them."""
    try:
        scan_repository.set_progress(scan_id, "抓取美股代號清單")
        names = universe.us_common_stocks()
        total = len(names)

        def on_progress(done: int) -> None:
            scan_repository.set_progress(scan_id, f"下載股價 {done:,} / {total:,} 檔")

        on_progress(0)
        bars = universe.download_bars(sorted(names), on_progress)
        scan_repository.set_progress(scan_id, "比對型態")
        result = vcp.screen(bars, BREAKOUT_DAYS)

        breakouts = [_to_dto(c, names, entry=c.close) for c in result.breakouts]
        setups = [_to_dto(c, names, entry=c.base.pivot) for c in result.setups]
        scan_repository.record_breakouts([(c.symbol, c.day, c.model_dump_json()) for c in breakouts])
        scan_repository.finish(
            scan_id,
            as_of=result.as_of.isoformat(),
            universe_size=result.universe_size,
            setups_json=_CANDIDATES.dump_json(setups).decode(),
        )
    except AppError as e:  # already carries a readable message
        log.warning("VCP scan %s failed: %s", scan_id, e)
        scan_repository.fail(scan_id, e.message)
    except Exception as e:  # noqa: BLE001
        log.exception("VCP scan %s failed", scan_id)
        scan_repository.fail(scan_id, f"掃描失敗:{e}")


def _to_dto(candidate: vcp.Candidate, names: dict[str, str], entry: float) -> VcpCandidate:
    """`entry` is where the trade would open: the breakout's close, or the pivot still ahead."""
    base = candidate.base
    return VcpCandidate(
        symbol=candidate.symbol,
        name=names.get(candidate.symbol, ""),
        day=candidate.day.isoformat(),
        close=round(candidate.close, 2),
        pivot=round(base.pivot, 2),
        stop=round(base.stop_for(entry), 2),
        rs=round(candidate.rs, 1),
        depths_pct=[round(depth * 100, 1) for depth in base.depths],
        base_bars=base.bars,
        volume_ratio=round(candidate.volume_ratio, 2),
    )
