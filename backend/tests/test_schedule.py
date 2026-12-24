"""Schedule tests: timing rules, the default jobs, the API, and what happens
when a job comes due, is overdue, is still running, or fails.

Offline and without real waiting: jobs run on the calling thread (InlineThread),
the catch-up delay is zero, and `now` is passed in, so no test depends on the clock.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from app.core import scheduler
from app.core.config import Settings
from app.exceptions import UpstreamError
from app.main import app
from app.repositories import schedule_repository
from app.schemas.schedule import JobIn, Schedule
from app.services import analysis_service, plan_outcome_service, portfolio_service, trade_plan_service
from app.services.scan import scan_service
from app.services.schedule import schedule_service, tasks, timing

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
US_CLOSE = {"type": "weekly", "days": WEEKDAYS, "time": "16:35", "timezone": "America/New_York"}
EVERY_4_HOURS = {"type": "interval", "hours": 4}
VCP_SCAN = {"kind": "vcp_scan"}
PORTFOLIO = {"kind": "portfolio_refresh"}


class InlineThread:
    """threading.Thread stand-in that does the work right away, on the calling thread."""

    def __init__(self, target, args, daemon):
        self._work = lambda: target(*args)

    def start(self):
        self._work()


@pytest.fixture
def schedule_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        schedule_repository, "get_settings", lambda: Settings(db_path=str(tmp_path / "schedule.db"))
    )
    monkeypatch.setattr(schedule_service, "threading", SimpleNamespace(Thread=InlineThread))
    monkeypatch.setattr(schedule_service, "CATCH_UP_DELAY_SECONDS", 0)
    schedule_repository.init_db()


@pytest.fixture
def client(schedule_db):
    return TestClient(app)


@pytest.fixture
def ran(monkeypatch) -> list[tuple[str, str]]:
    """Replace the real work; lists the (task kind, trigger) of everything that ran."""
    calls: list[tuple[str, str]] = []

    def run(task, trigger):
        calls.append((task.kind, trigger))
        return "完成"

    monkeypatch.setattr(tasks, "run", run)
    return calls


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def _schedule(**fields) -> Schedule:
    return TypeAdapter(Schedule).validate_python(fields)


def _add_due(next_run_at: str, **overrides) -> int:
    """Store a job that is due at the given UTC time, whatever the clock says."""
    job = JobIn(**{"name": "工作", "schedule": EVERY_4_HOURS, "task": VCP_SCAN, **overrides})
    columns = {**schedule_service._to_columns(job.model_copy(update={"enabled": False})), "enabled": True}
    return schedule_repository.insert_job(**{**columns, "next_run_at": schedule_service._iso(_utc(next_run_at))})


def _runs() -> list[tuple[str, str]]:
    return [(run.trigger, run.status) for run in schedule_service.list_runs(10)]


# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "after, expected",
    [
        ("2026-12-23T12:00", "2026-12-23T21:35"),  # later the same day (16:35 EST)
        ("2026-12-23T21:35", "2026-12-24T21:35"),  # exactly on time: the next one
        ("2026-12-25T22:00", "2026-12-28T21:35"),  # Friday evening -> Monday
        ("2026-07-01T12:00", "2026-07-01T20:35"),  # summer time: 16:35 EDT
        ("2026-03-06T22:00", "2026-03-09T20:35"),  # over the switch to summer time
    ],
)
def test_weekly_schedule(after, expected):
    assert timing.next_run(_schedule(**US_CLOSE), _utc(after)) == _utc(expected)


def test_weekly_schedule_uses_the_weekday_of_its_own_timezone():
    monday_morning = _schedule(type="weekly", days=["mon"], time="07:00", timezone="Asia/Taipei")
    # 07:00 on Monday in Taipei is still Sunday in UTC.
    assert timing.next_run(monday_morning, _utc("2026-12-25T00:00")) == _utc("2026-12-27T23:00")


@pytest.mark.parametrize(
    "hours, after, expected",
    [
        (4, "2026-12-23T13:10", "2026-12-23T16:00"),
        (4, "2026-12-23T16:00", "2026-12-23T20:00"),
        (12, "2026-12-23T13:10", "2026-12-24T00:00"),
        (1, "2026-12-23T23:59:59", "2026-12-24T00:00"),
    ],
)
def test_interval_schedule_is_aligned_to_utc_midnight(hours, after, expected):
    assert timing.next_run(_schedule(type="interval", hours=hours), _utc(after)) == _utc(expected)


def test_once_schedule():
    once = _schedule(type="once", run_at="2027-01-08T08:30", timezone="America/New_York")
    assert timing.next_run(once, _utc("2026-12-23T00:00")) == _utc("2027-01-08T13:30")
    assert timing.next_run(once, _utc("2027-01-08T13:30")) is None


def test_due_run_collapses_everything_missed_into_the_latest():
    schedule = _schedule(**EVERY_4_HOURS)
    due = timing.due_run(schedule, first_due=_utc("2026-12-20T04:00"), now=_utc("2026-12-23T13:10"))
    assert due == (_utc("2026-12-23T12:00"), _utc("2026-12-23T16:00"))


# ---------------------------------------------------------------------------
# Default jobs (config/schedule.yaml)
# ---------------------------------------------------------------------------

@pytest.fixture
def new_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        schedule_repository, "get_settings", lambda: Settings(db_path=str(tmp_path / "new.db"))
    )


def test_default_jobs_are_valid_and_wait_for_their_next_time(new_database):
    schedule_service.init()
    jobs = schedule_service.list_jobs()
    assert [job.task.kind for job in jobs] == ["analysis", "analysis", "analysis", "vcp_scan"]
    for job in jobs:
        tasks.validate(job.task)
        assert job.enabled
        assert datetime.fromisoformat(job.next_run_at) > datetime.now(timezone.utc)
        assert job.last_run is None


def test_default_jobs_are_added_only_to_a_new_database(new_database):
    schedule_service.init()
    for job in schedule_service.list_jobs():
        schedule_service.delete_job(job.id)
    schedule_service.init()  # the next start must not bring them back
    assert schedule_service.list_jobs() == []


def test_a_broken_default_job_does_not_stop_the_rest(new_database, monkeypatch):
    good = {"name": "好的", "schedule": EVERY_4_HOURS, "task": VCP_SCAN}
    too_late = {"type": "once", "run_at": "2020-01-01T08:30", "timezone": "UTC"}
    jobs = [{"name": "缺欄位"}, {**good, "name": "已過期", "schedule": too_late}, good]
    monkeypatch.setattr(schedule_service, "load_yaml", lambda path: {"jobs": jobs})
    schedule_service.init()
    assert [job.name for job in schedule_service.list_jobs()] == ["好的"]


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def _payload(**overrides) -> dict:
    task = {"kind": "analysis", "market": "us", "strategy": "trend_following", "symbols": [" aapl "]}
    return {"name": "收盤分析", "schedule": US_CLOSE, "task": task, **overrides}


def test_create_edit_and_delete_a_job(client):
    created = client.post("/api/jobs", json=_payload())
    assert created.status_code == 201
    job = created.json()["data"]
    assert job["enabled"] and job["catch_up"]
    assert job["task"]["symbols"] == ["AAPL"]
    assert job["schedule"] == US_CLOSE
    assert job["next_run_at"].endswith("+00:00")

    url = f"/api/jobs/{job['id']}"
    edited = client.put(url, json=_payload(name="早一點", schedule={**US_CLOSE, "time": "09:05"})).json()["data"]
    assert (edited["name"], edited["schedule"]["time"]) == ("早一點", "09:05")
    assert edited["next_run_at"] != job["next_run_at"]

    disabled = client.put(url, json=_payload(enabled=False)).json()["data"]
    assert (disabled["enabled"], disabled["next_run_at"]) == (False, None)

    assert client.delete(url).status_code == 200
    assert client.get("/api/jobs").json()["data"] == []


def test_unknown_job_is_404(client):
    assert client.put("/api/jobs/99", json=_payload()).status_code == 404
    assert client.delete("/api/jobs/99").status_code == 404
    assert client.post("/api/jobs/99/run").status_code == 404


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "  "},
        {"schedule": {**US_CLOSE, "days": []}},
        {"schedule": {**US_CLOSE, "time": "24:00"}},
        {"schedule": {**US_CLOSE, "timezone": "Mars/Olympus"}},
        {"schedule": {"type": "interval", "hours": 5}},
        {"schedule": {"type": "once", "run_at": "2020-01-01T08:30", "timezone": "UTC"}},
        {"task": {"kind": "analysis", "market": "us", "strategy": "trend_following", "model": "gpt"}},
        {"task": {"kind": "analysis", "market": "us", "strategy": "trend_following", "indicators": ["nope"]}},
        {"task": {"kind": "trade_plan", "symbols": [], "strategy": "trend_following"}},
        {"task": {"kind": "make_coffee"}},
    ],
)
def test_invalid_jobs_are_rejected_before_they_are_stored(client, overrides):
    resp = client.post("/api/jobs", json=_payload(**overrides))
    assert resp.status_code == 400
    assert resp.json()["message"]
    assert client.get("/api/jobs").json()["data"] == []


def test_a_disabled_job_may_be_incomplete(client):
    """Switching a job off must work even when its strategy no longer exists."""
    task = {"kind": "analysis", "market": "us", "strategy": "deleted_strategy"}
    job = client.post("/api/jobs", json=_payload(enabled=False, task=task)).json()["data"]
    resp = client.put(f"/api/jobs/{job['id']}", json=_payload(enabled=True, task=task))
    assert resp.status_code == 404
    assert "deleted_strategy" in resp.json()["message"]


def test_run_now(client, ran):
    job = client.post("/api/jobs", json=_payload(enabled=False)).json()["data"]
    resp = client.post(f"/api/jobs/{job['id']}/run")
    assert resp.status_code == 202
    assert ran == [("analysis", "manual")]

    [listed] = client.get("/api/jobs").json()["data"]
    assert (listed["enabled"], listed["next_run_at"]) == (False, None)
    [run] = client.get("/api/jobs/runs").json()["data"]
    assert listed["last_run"] == run
    assert (run["job_name"], run["trigger"], run["status"], run["message"]) == (
        "收盤分析", "manual", "succeeded", "完成",
    )


def test_run_now_refuses_a_second_run_at_the_same_time(client, ran):
    job_id = _add_due("2026-12-23T12:00")
    schedule_repository.create_run(schedule_repository.get_job(job_id), "manual", "2026-12-23T11:00:00+00:00")
    resp = client.post(f"/api/jobs/{job_id}/run")
    assert resp.status_code == 400
    assert "正在執行" in resp.json()["message"]
    assert ran == []


# ---------------------------------------------------------------------------
# Coming due
# ---------------------------------------------------------------------------

def test_a_due_job_runs_once_and_moves_on(schedule_db, ran):
    job_id = _add_due("2026-12-23T12:00")
    schedule_service.run_due(_utc("2026-12-23T11:59:59"))
    assert ran == []

    for second in (10, 30, 50):  # the scheduler keeps ticking
        schedule_service.run_due(_utc("2026-12-23T12:00") + timedelta(seconds=second))
    assert ran == [("vcp_scan", "schedule")]
    assert _runs() == [("schedule", "succeeded")]
    assert schedule_repository.get_job(job_id).next_run_at == "2026-12-23T16:00:00+00:00"


def test_missed_runs_are_caught_up_once(schedule_db, ran):
    """Off for three days: 18 runs missed, one is made up, then it's back to normal."""
    job_id = _add_due("2026-12-20T12:00")
    schedule_service.run_due(_utc("2026-12-23T13:10"))
    schedule_service.run_due(_utc("2026-12-23T13:11"))
    assert len(ran) == 1
    [run] = schedule_service.list_runs(10)
    assert (run.trigger, run.status) == ("catch_up", "succeeded")
    assert run.scheduled_for == "2026-12-23T12:00:00+00:00"  # the latest time that was missed
    assert schedule_repository.get_job(job_id).next_run_at == "2026-12-23T16:00:00+00:00"


def test_missed_runs_are_only_logged_without_catch_up(schedule_db, ran):
    job_id = _add_due("2026-12-20T12:00", catch_up=False)
    schedule_service.run_due(_utc("2026-12-23T13:10"))
    assert ran == []
    assert _runs() == [("schedule", "skipped")]
    assert schedule_repository.get_job(job_id).next_run_at == "2026-12-23T16:00:00+00:00"


def test_overdue_job_whose_latest_time_is_now_runs_normally(schedule_db, ran):
    _add_due("2026-12-20T12:00", catch_up=False)
    schedule_service.run_due(_utc("2026-12-23T16:00:15"))
    assert _runs() == [("schedule", "succeeded")]


@pytest.mark.parametrize("status", ["queued", "running"])
def test_an_unfinished_run_is_not_doubled(schedule_db, ran, status):
    record = schedule_repository.get_job(_add_due("2026-12-23T12:00"))
    run_id = schedule_repository.create_run(record, "schedule", "2026-12-23T08:00:00+00:00")
    if status == "running":
        schedule_repository.start_run(run_id)
    schedule_service.run_due(_utc("2026-12-23T12:00:10"))
    assert ran == []
    assert _runs() == [("schedule", "skipped"), ("schedule", status)]


def test_jobs_due_together_take_turns_with_the_scan_last(schedule_db, monkeypatch):
    """The usual start after a night off: everything missed is due at once."""
    for name, task in (("掃描", VCP_SCAN), ("模擬倉", PORTFOLIO), ("成績", {"kind": "scorecard_refresh"})):
        _add_due("2026-12-23T12:00", name=name, task=task)
    progress: list[dict[str, str]] = []

    def run(task, trigger):
        progress.append({run.job_name: run.status for run in schedule_service.list_runs(10)})
        if task.kind == "portfolio_refresh":
            raise UpstreamError("沒有網路")  # must not stop the ones waiting behind it
        return "完成"

    monkeypatch.setattr(tasks, "run", run)
    schedule_service.run_due(_utc("2026-12-23T13:10"))
    assert progress == [
        {"模擬倉": "running", "成績": "queued", "掃描": "queued"},
        {"模擬倉": "failed", "成績": "running", "掃描": "queued"},
        {"模擬倉": "failed", "成績": "succeeded", "掃描": "running"},
    ]


def test_an_error_halfway_does_not_strand_queued_runs(schedule_db, ran, monkeypatch):
    _add_due("2026-12-23T08:00")
    _add_due("2026-12-23T12:00", task=PORTFOLIO)
    claim = schedule_repository.claim

    def claim_first_only(record, next_run_at):
        if "portfolio" in record.task_json:
            raise RuntimeError("database is locked")
        return claim(record, next_run_at)

    monkeypatch.setattr(schedule_repository, "claim", claim_first_only)
    with pytest.raises(RuntimeError):
        schedule_service.run_due(_utc("2026-12-23T12:00:10"))
    assert ran == [("vcp_scan", "schedule")]


def test_a_one_time_job_turns_itself_off(schedule_db, ran):
    once = {"type": "once", "run_at": "2026-12-23T12:00", "timezone": "UTC"}
    job_id = _add_due("2026-12-23T12:00", schedule=once)
    schedule_service.run_due(_utc("2026-12-23T12:00:10"))
    assert ran == [("vcp_scan", "event")]
    job = schedule_repository.get_job(job_id)
    assert (job.enabled, job.next_run_at) == (False, None)


def test_a_run_can_be_claimed_only_once(schedule_db):
    """Two backends on one database must not both start the same run."""
    record = schedule_repository.get_job(_add_due("2026-12-23T12:00"))
    assert schedule_repository.claim(record, "2026-12-23T16:00:00+00:00") is True
    assert schedule_repository.claim(record, "2026-12-23T16:00:00+00:00") is False


@pytest.mark.parametrize("error", [UpstreamError("沒有網路"), RuntimeError("沒有網路")])
def test_failures_end_up_in_the_run_log(schedule_db, monkeypatch, error):
    def run(task, trigger):
        raise error

    monkeypatch.setattr(tasks, "run", run)
    _add_due("2026-12-23T12:00")
    schedule_service.run_due(_utc("2026-12-23T12:00:10"))
    [run] = schedule_service.list_runs(10)
    assert (run.status, run.message) == ("failed", "沒有網路")


def test_unfinished_runs_are_marked_failed_after_a_restart(schedule_db):
    going, waiting = (schedule_repository.get_job(_add_due("2026-12-23T12:00")) for _ in range(2))
    schedule_repository.start_run(schedule_repository.create_run(going, "schedule", "2026-12-23T12:00:00+00:00"))
    schedule_repository.create_run(waiting, "schedule", "2026-12-23T12:00:00+00:00")
    assert schedule_repository.fail_stale_running() == 2
    assert _runs() == [("schedule", "failed"), ("schedule", "failed")]


# ---------------------------------------------------------------------------
# Tasks: one line on success, an AppError on failure
# ---------------------------------------------------------------------------

def _run_task(**fields) -> str:
    return tasks.run(JobIn(name="x", schedule=EVERY_4_HOURS, task=fields).task, "schedule")


def test_analysis_task(monkeypatch):
    received = {}

    def run_blocking(**kwargs):
        received.update(kwargs)
        return SimpleNamespace(id=12, status="succeeded", error=None)

    monkeypatch.setattr(analysis_service, "run_blocking", run_blocking)
    fields = {"kind": "analysis", "market": "crypto", "strategy": "mean_reversion", "interval": "4h"}
    assert _run_task(**fields) == "分析 #12 完成"
    assert (received["market"], received["interval"], received["trigger"]) == ("crypto", "4h", "schedule")

    monkeypatch.setattr(
        analysis_service, "run_blocking",
        lambda **kwargs: SimpleNamespace(id=13, status="failed", error="claude 逾時"),
    )
    with pytest.raises(UpstreamError, match="claude 逾時"):
        _run_task(**fields)


def test_trade_plan_task_goes_on_after_a_failing_symbol(monkeypatch):
    def run_blocking(request):
        if request.symbol == "TSLA":
            return SimpleNamespace(plan=None, error="claude 逾時")
        return SimpleNamespace(plan=SimpleNamespace(direction="bullish"), error=None)

    monkeypatch.setattr(trade_plan_service, "run_blocking", run_blocking)
    fields = {"kind": "trade_plan", "strategy": "trend_following"}
    assert _run_task(**fields, symbols=["AAPL", "2330.TW"]) == "AAPL 看多、2330.TW 看多"
    with pytest.raises(UpstreamError) as failure:
        _run_task(**fields, symbols=["TSLA", "AAPL"])
    assert failure.value.message == "TSLA 失敗(claude 逾時)、AAPL 看多"


def test_portfolio_task_reports_exits_and_missing_prices(monkeypatch):
    def position(id, symbol, status, exit_reason=None):
        return {"id": id, "symbol": symbol, "status": status, "exit_reason": exit_reason}

    before = [
        position(1, "AAPL", "open"), position(2, "TSLA", "open"), position(3, "OLD", "stopped", "invalid"),
        position(4, "MSFT", "open"),
    ]
    monkeypatch.setattr(portfolio_service, "snapshot", lambda: {"positions": before})
    # MSFT was closed by hand while the refresh ran: not something the refresh did.
    after = [
        before[0], position(2, "TSLA", "stopped", "invalid"), before[2], position(4, "MSFT", "closed", "manual"),
    ]
    monkeypatch.setattr(portfolio_service, "refresh", lambda: {"positions": after, "missing_symbols": ["AAPL"]})
    assert _run_task(kind="portfolio_refresh") == "更新 3 筆持倉,出場:TSLA 停損,抓不到行情:AAPL"

    monkeypatch.setattr(
        portfolio_service, "refresh",
        lambda: {"positions": before, "missing_symbols": ["AAPL", "MSFT", "TSLA"]},
    )
    with pytest.raises(UpstreamError, match="抓不到任何持倉的行情"):
        _run_task(kind="portfolio_refresh")


def test_scorecard_task(monkeypatch):
    result = {
        "overall": {"plans": 5, "open": 2, "closed": 1},
        "fetch_failures": [{"symbol": "BTC-USD"}, {"symbol": "BTC-USD"}],
    }
    monkeypatch.setattr(plan_outcome_service, "refresh", lambda: result)
    assert _run_task(kind="scorecard_refresh") == "共 5 份計畫,進行中 2、已結束 1,抓不到 K 線:BTC-USD"


def test_vcp_task(monkeypatch):
    report = SimpleNamespace(
        as_of="2026-12-22", setups=[1, 2, 3],
        breakouts=[SimpleNamespace(day="2026-12-22"), SimpleNamespace(day="2026-12-19")],
    )
    monkeypatch.setattr(scan_service, "report", lambda: report)
    monkeypatch.setattr(scan_service, "run_blocking", lambda: SimpleNamespace(status="succeeded", error=None))
    assert _run_task(kind="vcp_scan") == "2026-12-22 收盤:突破 1 檔、等待突破 3 檔"

    monkeypatch.setattr(scan_service, "run_blocking", lambda: SimpleNamespace(status="failed", error="沒有網路"))
    with pytest.raises(UpstreamError, match="沒有網路"):
        _run_task(kind="vcp_scan")


# ---------------------------------------------------------------------------
# The scheduler thread
# ---------------------------------------------------------------------------

def test_scheduler_keeps_ticking_after_an_error_until_stopped(monkeypatch):
    ticks: list[datetime] = []
    enough = threading.Event()

    def run_due(now):
        ticks.append(now)
        if len(ticks) == 3:
            enough.set()
        raise RuntimeError("database is locked")

    monkeypatch.setattr(schedule_service, "run_due", run_due)
    monkeypatch.setattr(scheduler, "TICK_SECONDS", 0.01)
    scheduler.start()
    assert enough.wait(timeout=5)
    scheduler.stop()
    time.sleep(0.05)
    count = len(ticks)
    time.sleep(0.05)
    assert len(ticks) == count
