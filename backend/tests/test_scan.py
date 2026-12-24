"""VCP scan tests: symbol list, price download checks, and the scan's life cycle.

Offline: the symbol directory and yf.download are replaced by canned data, and
scan_repository points at a throwaway database.
"""
from __future__ import annotations

import time
from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.exceptions import UpstreamError
from app.main import app
from app.repositories import scan_repository
from app.services.scan import scan_service, universe, vcp

_NEW_YORK = ZoneInfo("America/New_York")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        scan_repository, "get_settings", lambda: Settings(db_path=str(tmp_path / "scan.db"))
    )
    scan_repository.init_db()
    return TestClient(app)


# ---------------------------------------------------------------------------
# Symbol list
# ---------------------------------------------------------------------------

_NASDAQ_LISTED = """\
Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
AAPL|Apple Inc. - Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust, Series 1|G|N|N|100|Y|N
ZAZZT|Tick Pilot Test Stock Class A Common Stock|G|Y|N|100|N|N
ABCDW|Abcd Holdings - Warrant|S|N|N|100|N|N
SPACU|Spac One Acquisition Corp. - Unit|S|N|N|100|N|N
File Creation Time: 1223202622:01|||||||
"""
_OTHER_LISTED = """\
ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
BRK.B|Berkshire Hathaway Inc. Class B Common Stock|N|BRK.B|N|1|N|BRK.B
BABA|Alibaba Group Holding Limited American Depositary Shares|N|BABA|N|100|N|BABA
BAC$L|Bank of America Corporation Non Cumulative Perpetual Preferred Stock|N|BACpL|N|100|N|BAC-L
File Creation Time: 1223202622:01||||||||
"""


def test_us_common_stocks_keeps_only_common_stock(monkeypatch):
    def get(url, timeout):
        text = _NASDAQ_LISTED if "nasdaqlisted" in url else _OTHER_LISTED
        return SimpleNamespace(text=text, raise_for_status=lambda: None)

    monkeypatch.setattr(universe.requests, "get", get)
    assert universe.us_common_stocks() == {
        "AAPL": "Apple Inc.",
        "BRK-B": "Berkshire Hathaway Inc.",  # Yahoo's spelling
        "BABA": "Alibaba Group Holding Limited",
    }


def test_unreachable_symbol_list_is_an_upstream_error(monkeypatch):
    def get(url, timeout):
        raise requests.ConnectionError("no network")

    monkeypatch.setattr(universe.requests, "get", get)
    with pytest.raises(UpstreamError, match="代號清單"):
        universe.us_common_stocks()


# ---------------------------------------------------------------------------
# Price download
# ---------------------------------------------------------------------------

def _table(symbols: list[str], days: list[str], missing: dict[str, list[str]] | None = None) -> pd.DataFrame:
    """A yf.download() result: (field, symbol) columns; `missing` maps a day to symbols without a bar."""
    index = pd.DatetimeIndex(days)
    columns = pd.MultiIndex.from_product([["Close", "High", "Low", "Volume"], symbols])
    table = pd.DataFrame(100.0, index=index, columns=columns)
    for day, absent in (missing or {}).items():
        for symbol in absent:
            table.loc[pd.Timestamp(day), (slice(None), symbol)] = np.nan
    return table


def _new_york(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=_NEW_YORK)


def test_todays_bar_counts_only_after_the_close():
    table = _table(["A", "B"], ["2026-12-21", "2026-12-22"])
    during_session = universe.finished_days(table, _new_york("2026-12-22T11:00"))
    assert [day.date() for day in during_session.index] == [date(2026, 12, 21)]
    after_close = universe.finished_days(table, _new_york("2026-12-22T17:00"))
    assert len(after_close) == 2


def test_finished_days_uses_new_york_time():
    table = _table(["A"], ["2026-12-21", "2026-12-22"])
    taipei_night = datetime(2026, 12, 23, 0, 30, tzinfo=ZoneInfo("Asia/Taipei"))  # 11:30 in New York
    assert len(universe.finished_days(table, taipei_night)) == 1


def test_a_day_most_stocks_have_no_bar_for_is_dropped():
    symbols = ["A", "B", "C", "D"]
    table = _table(symbols, ["2026-12-18", "2026-12-21", "2026-12-22"], {
        "2026-12-21": ["A"],  # one gap is normal
        "2026-12-22": ["A", "B", "C"],  # Yahoo hasn't got this day yet
    })
    kept = universe.finished_days(table, _new_york("2026-12-23T08:00"))
    assert [day.date().day for day in kept.index] == [18, 21]


def test_download_bars_works_in_chunks_and_reports_progress(monkeypatch):
    requested: list[list[str]] = []

    def download(symbols, **_options):
        requested.append(symbols)
        return _table(symbols, ["2025-01-02", "2025-01-03"])

    monkeypatch.setattr(universe, "_CHUNK_SIZE", 2)
    monkeypatch.setattr(universe.yf, "download", download)
    progress: list[int] = []
    bars = universe.download_bars(["A", "B", "C"], progress.append)
    assert requested == [["A", "B"], ["C"]]
    assert progress == [2, 3]
    assert list(bars.close.columns) == ["A", "B", "C"]


def test_patchy_download_is_refused(monkeypatch):
    def download(symbols, **_options):
        days = ["2025-01-02", "2025-01-03"]
        return _table(symbols, days, {day: symbols[1:] for day in days})

    monkeypatch.setattr(universe.yf, "download", download)
    with pytest.raises(UpstreamError, match="1 / 10 檔"):
        universe.download_bars([f"S{i}" for i in range(10)], lambda done: None)


# ---------------------------------------------------------------------------
# A scan from start to finish
# ---------------------------------------------------------------------------

def _candidate(symbol: str, day: date, close: float) -> vcp.Candidate:
    base = vcp.Base(depths=(0.2, 0.05), pivot=100.0, last_low=95.0, high=101.0, pivot_bars=6, bars=30)
    return vcp.Candidate(symbol=symbol, day=day, close=close, rs=91.234, volume_ratio=1.876, base=base)


def _fake_market(monkeypatch, *, breakouts=(), setups=(), as_of=date(2026, 12, 21)) -> None:
    monkeypatch.setattr(universe, "us_common_stocks", lambda: {"AAA": "Triple A Inc.", "BBB": "Bee Corp"})
    monkeypatch.setattr(universe, "download_bars", lambda symbols, on_progress: on_progress(len(symbols)))
    result = vcp.ScreenResult(as_of, 2, breakouts=list(breakouts), setups=list(setups))
    monkeypatch.setattr(vcp, "screen", lambda bars, breakout_days: result)


def test_report_before_any_scan(client):
    data = client.get("/api/scans/vcp").json()["data"]
    assert data["run"] is None
    assert data["as_of"] is None
    assert data["setups"] == data["breakouts"] == []


def test_scan_in_the_background_ends_up_in_the_report(client, monkeypatch):
    day = date(2026, 12, 21)
    _fake_market(monkeypatch, breakouts=[_candidate("AAA", day, 102.0)], setups=[_candidate("BBB", day, 98.0)])

    started = client.post("/api/scans/vcp")
    assert started.status_code == 202
    assert started.json()["data"]["run"]["status"] == "running"

    deadline = time.monotonic() + 5
    while (data := client.get("/api/scans/vcp").json()["data"])["run"]["status"] == "running":
        assert time.monotonic() < deadline
        time.sleep(0.02)

    assert data["run"]["status"] == "succeeded"
    assert (data["as_of"], data["universe_size"]) == ("2026-12-21", 2)
    [setup] = data["setups"]
    assert setup == {
        "symbol": "BBB", "name": "Bee Corp", "day": "2026-12-21", "close": 98.0, "pivot": 100.0,
        "stop": 95.0, "rs": 91.2, "depths_pct": [20.0, 5.0], "base_bars": 30, "volume_ratio": 1.88,
    }
    [breakout] = data["breakouts"]
    assert (breakout["symbol"], breakout["close"]) == ("AAA", 102.0)


def test_recorded_breakout_keeps_its_first_version(client, monkeypatch):
    """The record must stay as it was seen that day, even if Yahoo later revises the bar."""
    day = date(2026, 12, 21)
    _fake_market(monkeypatch, breakouts=[_candidate("AAA", day, 102.0)])
    scan_service.run_blocking()
    revised = [_candidate("AAA", day, 103.0), _candidate("BBB", date(2026, 12, 22), 101.0)]
    _fake_market(monkeypatch, breakouts=revised, as_of=date(2026, 12, 22))
    scan_service.run_blocking()

    breakouts = scan_service.report().breakouts
    assert [(b.symbol, b.day, b.close) for b in breakouts] == [
        ("BBB", "2026-12-22", 101.0), ("AAA", "2026-12-21", 102.0),
    ]


def test_failed_scan_keeps_the_last_good_list(client, monkeypatch):
    _fake_market(monkeypatch, setups=[_candidate("BBB", date(2026, 12, 21), 98.0)])
    scan_service.run_blocking()

    def unreachable():
        raise UpstreamError("抓不到美股代號清單")

    monkeypatch.setattr(universe, "us_common_stocks", unreachable)
    assert scan_service.run_blocking().status == "failed"

    data = client.get("/api/scans/vcp").json()["data"]
    assert (data["run"]["status"], data["run"]["error"]) == ("failed", "抓不到美股代號清單")
    assert [setup["symbol"] for setup in data["setups"]] == ["BBB"]


def test_only_one_scan_at_a_time(client):
    assert scan_repository.create_running() is not None
    resp = client.post("/api/scans/vcp")
    assert resp.status_code == 400
    assert "進行中" in resp.json()["message"]

    assert scan_repository.fail_stale_running() == 1  # what a restart does
    assert scan_repository.create_running() is not None
