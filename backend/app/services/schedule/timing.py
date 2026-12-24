"""When a schedule runs next. Pure functions: the current time is always an argument."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import NamedTuple, get_args
from zoneinfo import ZoneInfo

from app.schemas.schedule import IntervalSchedule, OnceSchedule, Schedule, Weekday, WeeklySchedule

_WEEKDAYS = get_args(Weekday)


class DueRun(NamedTuple):
    slot: datetime  # the latest of the schedule's times that has passed
    upcoming: datetime | None  # the next one, None when there is none left


def next_run(schedule: Schedule, after: datetime) -> datetime | None:
    """The schedule's first time later than `after`, in UTC; None when there is none left."""
    match schedule:
        case WeeklySchedule():
            return _next_weekly(schedule, after)
        case IntervalSchedule():
            return _next_interval(schedule, after)
        case OnceSchedule():
            return _next_once(schedule, after)


def due_run(schedule: Schedule, first_due: datetime, now: datetime) -> DueRun:
    """Collapse every time from `first_due` (one of the schedule's times) up to `now` into the latest."""
    slot = first_due
    upcoming = next_run(schedule, slot)
    while upcoming is not None and upcoming <= now:
        slot, upcoming = upcoming, next_run(schedule, upcoming)
    return DueRun(slot, upcoming)


def _next_weekly(schedule: WeeklySchedule, after: datetime) -> datetime:
    zone = ZoneInfo(schedule.timezone)
    today = after.astimezone(zone).date()
    wall_clock = time.fromisoformat(schedule.time)
    candidates = (
        datetime.combine(day, wall_clock, zone).astimezone(timezone.utc)
        # Eight days: today's time may have passed, which leaves the same weekday next week.
        for day in (today + timedelta(days=offset) for offset in range(8))
        if _WEEKDAYS[day.weekday()] in schedule.days
    )
    return next(run_at for run_at in candidates if run_at > after)


def _next_interval(schedule: IntervalSchedule, after: datetime) -> datetime:
    after = after.astimezone(timezone.utc)
    midnight = after.replace(hour=0, minute=0, second=0, microsecond=0)
    step = timedelta(hours=schedule.hours)  # always a divisor of 24 hours
    return midnight + step * ((after - midnight) // step + 1)


def _next_once(schedule: OnceSchedule, after: datetime) -> datetime | None:
    run_at = schedule.run_at.replace(tzinfo=ZoneInfo(schedule.timezone)).astimezone(timezone.utc)
    return run_at if run_at > after else None
