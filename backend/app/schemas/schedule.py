"""Schedule DTOs: when a job runs, what it does, and how its runs went.

JobIn is what the page sends, what config/schedule.yaml lists, and (split into
its schedule and its task) what the database stores.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal, Optional, Union
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, Field, NaiveDatetime, StringConstraints

from app.schemas.request import AnalysisInterval, Timeframe

# In datetime.weekday() order.
Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@lru_cache
def _timezones() -> set[str]:
    return available_timezones()


def _known_timezone(name: str) -> str:
    if name not in _timezones():
        raise ValueError(f"unknown timezone '{name}'")
    return name


Timezone = Annotated[str, AfterValidator(_known_timezone)]
Symbol = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=20)]


# --- when --------------------------------------------------------------------


class WeeklySchedule(BaseModel):
    """At a wall-clock time on the chosen weekdays; daylight saving is followed."""

    type: Literal["weekly"]
    days: list[Weekday] = Field(..., min_length=1)
    time: str = Field(..., pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM")
    timezone: Timezone


class IntervalSchedule(BaseModel):
    """Every N hours counted from midnight UTC, so runs line up with crypto bars."""

    type: Literal["interval"]
    hours: Literal[1, 2, 3, 4, 6, 8, 12]


class OnceSchedule(BaseModel):
    """A single moment, e.g. right after a data release."""

    type: Literal["once"]
    run_at: NaiveDatetime = Field(..., description="wall-clock time in `timezone`")
    timezone: Timezone


Schedule = Annotated[
    Union[WeeklySchedule, IntervalSchedule, OnceSchedule], Field(discriminator="type")
]


# --- what --------------------------------------------------------------------


class AnalysisTask(BaseModel):
    kind: Literal["analysis"]
    market: str
    strategy: str
    model: Optional[str] = None
    symbols: Optional[list[Symbol]] = Field(None, max_length=20, description="defaults to watchlist.yaml")
    interval: AnalysisInterval = "1d"
    data_source: Optional[str] = None
    indicators: Optional[list[str]] = Field(None, max_length=20)


class TradePlanTask(BaseModel):
    """One plan per symbol."""

    kind: Literal["trade_plan"]
    symbols: list[Symbol] = Field(..., min_length=1, max_length=10)
    interval: Timeframe = "1d"
    strategy: str
    model: Optional[str] = None
    data_source: Optional[str] = None


class PortfolioRefreshTask(BaseModel):
    kind: Literal["portfolio_refresh"]


class ScorecardRefreshTask(BaseModel):
    kind: Literal["scorecard_refresh"]


class VcpScanTask(BaseModel):
    kind: Literal["vcp_scan"]


Task = Annotated[
    Union[AnalysisTask, TradePlanTask, PortfolioRefreshTask, ScorecardRefreshTask, VcpScanTask],
    Field(discriminator="kind"),
]


# --- jobs and runs -----------------------------------------------------------


class JobIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    enabled: bool = True
    catch_up: bool = Field(True, description="run once later if its time passed while the backend was off")
    schedule: Schedule
    task: Task


class JobRunOut(BaseModel):
    id: int
    job_id: int
    job_name: str  # as it was at the time; the job may be renamed or deleted since
    trigger: str  # schedule | catch_up | manual
    status: str  # queued | running | succeeded | failed | skipped
    message: Optional[str] = None  # what it produced, or why it failed or was skipped
    scheduled_for: str
    started_at: str  # when it was queued, until it starts
    finished_at: Optional[str] = None


class JobOut(JobIn):
    id: int
    next_run_at: Optional[str] = None  # UTC; None while disabled
    last_run: Optional[JobRunOut] = None
