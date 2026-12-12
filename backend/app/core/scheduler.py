"""Background scheduler: registers recurring + special-event analysis jobs
from config/schedule.yaml (APScheduler).
"""
from __future__ import annotations

import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import CONFIG_DIR, load_yaml
from app.services import analysis_service

log = logging.getLogger("invest.scheduler")

scheduler = BackgroundScheduler()


def _run(
    name: str, market: str, strategy: str, model: str | None, trigger: str,
    data_source: str | None = None, indicators: list[str] | None = None,
) -> None:
    try:
        log.info("Running scheduled analysis: %s (%s/%s)", name, market, strategy)
        result = analysis_service.run_blocking(
            market=market, strategy=strategy, model=model, trigger=trigger, data_source=data_source,
            indicators=indicators,
        )
        log.info("Done %s -> analysis id=%s", name, result.id)
    except Exception as e:  # noqa: BLE001
        log.exception("Scheduled job %s failed: %s", name, e)


def _parse_dt(value) -> datetime | None:
    if isinstance(value, datetime):
        return value
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    return None


def load_schedule() -> list[str]:
    cfg = load_yaml(CONFIG_DIR / "schedule.yaml")
    added: list[str] = []

    for job in cfg.get("recurring", []) or []:
        if not job.get("enabled", True):
            continue
        name = job["name"]
        if job.get("cron"):
            trig = CronTrigger.from_crontab(job["cron"], timezone=job.get("timezone"))
        elif job.get("interval_minutes"):
            trig = IntervalTrigger(minutes=int(job["interval_minutes"]))
        else:
            log.warning("Job %s missing cron/interval_minutes, skipped", name)
            continue
        scheduler.add_job(
            _run, trig, id=name, replace_existing=True,
            kwargs=dict(name=name, market=job["market"], strategy=job["strategy"],
                        model=job.get("model"), trigger="schedule",
                        data_source=job.get("data_source"), indicators=job.get("indicators")),
        )
        added.append(name)

    for ev in cfg.get("special_events", []) or []:
        if not ev.get("enabled", True):
            continue
        name = ev["name"]
        when = _parse_dt(ev.get("run_at"))
        if when is None:
            log.warning("Special event %s has unparseable run_at, skipped", name)
            continue
        if when < datetime.now():
            log.warning("Special event %s time already passed (%s), skipped", name, when)
            continue
        scheduler.add_job(
            _run, DateTrigger(run_date=when), id=name, replace_existing=True,
            kwargs=dict(name=name, market=ev["market"], strategy=ev["strategy"],
                        model=ev.get("model"), trigger="event",
                        data_source=ev.get("data_source"), indicators=ev.get("indicators")),
        )
        added.append(name)

    return added


def start() -> None:
    if not scheduler.running:
        load_schedule()
        scheduler.start()


def reload() -> list[str]:
    scheduler.remove_all_jobs()
    return load_schedule()


def jobs_info() -> list[dict]:
    return [
        {
            "id": j.id,
            "next_run": j.next_run_time.isoformat() if j.next_run_time else None,
            "trigger": str(j.trigger),
        }
        for j in scheduler.get_jobs()
    ]
