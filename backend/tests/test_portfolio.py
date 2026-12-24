"""Paper-portfolio tests: fully offline (the provider is a fake object and
portfolio_repository points at a throwaway temp SQLite file).

Covers: import validation + dedupe, adding one position by hand (level
order), the refresh scenarios (stop hit / confirm-only / take-profit / short
positions / same-day both -> conservative stop), entry-price backfill (incl.
the entry-date roll-forward), closing by hand, the frozen-at-exit SPY window,
the hand-computed summary math, DELETE success/404, and the migration of a
database created before shorts and take-profits.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.repositories import portfolio_repository
from app.services import portfolio_service


@pytest.fixture
def portfolio_db(tmp_path, monkeypatch):
    """Point portfolio_repository at a fresh temp database and initialize it."""
    db_path = tmp_path / "portfolio.db"
    monkeypatch.setattr(
        portfolio_repository, "get_settings", lambda: Settings(db_path=str(db_path))
    )
    portfolio_repository.init_db()
    return db_path


@pytest.fixture
def client(portfolio_db):
    # No context manager -> lifespan (and the scheduler) never starts.
    return TestClient(app)


class FakeProvider:
    """Stand-in Provider: fetch_all() serves canned DataFrames, records calls."""

    name = "fake"
    label = "Fake"
    supported_markets = {"us", "crypto", "tw"}
    supported_intervals = {"1d"}

    def __init__(self, frames: dict):
        self.frames = frames
        self.calls: list[tuple] = []

    def is_ready(self) -> bool:
        return True

    def fetch_all(self, market, symbols, period_days, interval):
        self.calls.append((market, tuple(sorted(symbols)), period_days, interval))
        return {sym: self.frames.get(sym) for sym in symbols}


def _df(rows: list[tuple]) -> pd.DataFrame:
    """rows: (date, high, low, close) -> provider-shaped OHLCV DataFrame."""
    return pd.DataFrame(
        {
            "Open": [r[3] for r in rows],
            "High": [r[1] for r in rows],
            "Low": [r[2] for r in rows],
            "Close": [r[3] for r in rows],
            "Volume": [0] * len(rows),
        },
        index=pd.to_datetime([r[0] for r in rows]),
    )


_SPY_DF = _df(
    [
        ("2025-06-02", 500.0, 495.0, 498.0),
        ("2025-06-03", 502.0, 497.0, 500.0),
        ("2025-06-04", 504.0, 499.0, 502.0),
        ("2025-06-05", 506.0, 501.0, 504.0),
        ("2025-06-06", 508.0, 503.0, 506.0),
    ]
)


def _use_provider(monkeypatch, frames: dict) -> FakeProvider:
    fake = FakeProvider(frames)
    monkeypatch.setattr(portfolio_service.providers, "get_provider", lambda name: fake)
    return fake


def _import(client, positions: list[dict]):
    return client.post("/api/portfolio/import", json={"positions": positions})


# ---------------------------------------------------------------------------
# Import: success / dedupe / validation -> 400
# ---------------------------------------------------------------------------

def test_import_success_then_dedupe_skips(client):
    payload = [
        {"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02",
         "confirm": 110.0, "invalid": 95.0, "note": "訊號A"},
        {"source": "tg", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02"},
    ]
    resp = _import(client, payload)
    assert resp.status_code == 200
    assert resp.json()["data"] == {"imported": 2, "skipped": 0}

    # Same source+symbol+entry_date again -> both skipped, nothing new.
    resp = _import(client, payload)
    assert resp.json()["data"] == {"imported": 0, "skipped": 2}

    data = client.get("/api/portfolio").json()["data"]
    assert data["summary"]["count"] == 2
    pos = data["positions"][0]
    # Not refreshed yet: prices and return stay null, status open.
    assert pos["status"] == "open"
    assert pos["entry_price"] is None
    assert pos["last_price"] is None
    assert pos["return_pct"] is None
    assert pos["confirm_touched"] is False
    assert data["refreshed_at"] is None


def test_import_duplicate_within_one_batch_is_skipped(client):
    same = {"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02"}
    resp = _import(client, [same, dict(same)])
    assert resp.json()["data"] == {"imported": 1, "skipped": 1}


def test_import_bad_market_returns_400(client):
    resp = _import(client, [{"source": "tg", "symbol": "AAPL",
                             "market": "jp", "entry_date": "2025-06-02"}])
    assert resp.status_code == 400
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "market" in body["message"]


@pytest.mark.parametrize("bad_date", ["06/02/2025", "2025-6-2", "2025-13-01", "not-a-date"])
def test_import_bad_entry_date_returns_400(client, bad_date):
    resp = _import(client, [{"source": "tg", "symbol": "AAPL", "entry_date": bad_date}])
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "BAD_REQUEST"


def test_import_blank_source_or_symbol_returns_400(client):
    resp = _import(client, [{"source": "  ", "symbol": "AAPL", "entry_date": "2025-06-02"}])
    assert resp.status_code == 400
    resp = _import(client, [{"source": "tg", "symbol": "", "entry_date": "2025-06-02"}])
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Refresh scenario (a): stop-loss hit -> stopped at the invalid price,
# SPY window frozen at exit_date. Exercised through the API.
# ---------------------------------------------------------------------------

def test_refresh_stop_hit_settles_at_invalid_and_freezes_spy(client, monkeypatch):
    _import(client, [{"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02",
                      "entry_price": 100.0, "confirm": 110.0, "invalid": 95.0}])
    fake = _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "AAPL": _df([
            ("2025-06-02", 105.0, 99.0, 100.0),
            ("2025-06-03", 106.0, 98.0, 105.0),
            ("2025-06-04", 108.0, 94.0, 96.0),   # low 94 <= invalid 95 -> stop
            ("2025-06-05", 120.0, 96.0, 118.0),  # after the stop: ignored
        ]),
    })

    resp = client.post("/api/portfolio/refresh")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["refreshed_at"] is not None

    pos = data["positions"][0]
    assert pos["status"] == "stopped"
    assert pos["exit_date"] == "2025-06-04"
    assert pos["exit_price"] == 95.0
    assert pos["exit_reason"] == "invalid"
    assert pos["confirm_touched"] is False  # highs never reached 110 before the stop
    assert pos["return_pct"] == pytest.approx(-5.0)  # 95/100 - 1

    # SPY window frozen at exit_date's close (502), not the latest close (506).
    row = portfolio_repository.list_all()[0]
    assert row["spy_entry"] == 498.0
    assert row["spy_exit"] == 502.0

    # SPY was fetched together with the us batch.
    us_calls = [c for c in fake.calls if c[0] == "us"]
    assert us_calls and "SPY" in us_calls[0][1]

    # GET returns the same settled state.
    again = client.get("/api/portfolio").json()["data"]["positions"][0]
    assert again["status"] == "stopped"
    assert again["return_pct"] == pytest.approx(-5.0)


# ---------------------------------------------------------------------------
# Refresh scenario (b): confirm touched, no stop -> stays open, mark only.
# ---------------------------------------------------------------------------

def test_refresh_confirm_touch_marks_but_keeps_open(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02",
        "entry_price": 200.0, "confirm": 210.0, "invalid": 190.0,
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "MSFT": _df([
            ("2025-06-02", 205.0, 198.0, 200.0),
            ("2025-06-03", 211.0, 195.0, 208.0),  # high 211 >= confirm 210 -> mark
            ("2025-06-04", 212.0, 200.0, 209.0),
        ]),
    })

    snap = portfolio_service.refresh()
    pos = snap["positions"][0]
    assert pos["status"] == "open"
    assert pos["confirm_touched"] is True
    assert pos["exit_date"] is None and pos["exit_price"] is None
    assert pos["last_price"] == 209.0
    assert pos["last_date"] == "2025-06-04"
    assert pos["return_pct"] == pytest.approx(4.5)  # 209/200 - 1

    # Open position: SPY window end is the latest SPY close.
    row = portfolio_repository.list_all()[0]
    assert row["spy_entry"] == 498.0
    assert row["spy_exit"] == 506.0


# ---------------------------------------------------------------------------
# Refresh scenario (c): same day touches both -> conservative stop wins.
# ---------------------------------------------------------------------------

def test_refresh_same_day_confirm_and_invalid_stops_conservatively(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "TSLA", "market": "us", "entry_date": "2025-06-02",
        "entry_price": 300.0, "confirm": 320.0, "invalid": 290.0,
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "TSLA": _df([
            ("2025-06-02", 310.0, 295.0, 300.0),
            ("2025-06-03", 325.0, 285.0, 310.0),  # high >= confirm AND low <= invalid
        ]),
    })

    snap = portfolio_service.refresh()
    pos = snap["positions"][0]
    assert pos["status"] == "stopped"          # stop wins over the confirm touch
    assert pos["exit_date"] == "2025-06-03"
    assert pos["exit_price"] == 290.0
    assert pos["confirm_touched"] is True      # the touch is still recorded
    assert pos["return_pct"] == pytest.approx(-10.0 / 3)  # 290/300 - 1


# ---------------------------------------------------------------------------
# Entry-price backfill from the daily close (incl. date roll-forward).
# ---------------------------------------------------------------------------

def test_refresh_backfills_entry_price_from_entry_date_close(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "AMD", "market": "us", "entry_date": "2025-06-02",
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "AMD": _df([
            ("2025-06-02", 101.0, 98.0, 100.0),
            ("2025-06-03", 103.0, 99.0, 102.0),
        ]),
    })

    pos = portfolio_service.refresh()["positions"][0]
    assert pos["entry_price"] == 100.0         # entry_date's own close
    assert pos["entry_date"] == "2025-06-02"   # unchanged
    assert pos["note"] is None                 # no shift -> no note
    assert pos["return_pct"] == pytest.approx(2.0)


def test_refresh_rolls_entry_forward_when_entry_date_has_no_bar(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "NVDA", "market": "us",
        "entry_date": "2025-06-01",  # Sunday: no bar that day
        "note": "原始備註",
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "NVDA": _df([
            ("2025-06-02", 102.0, 98.0, 100.0),  # first trading day after entry
            ("2025-06-03", 106.0, 101.0, 104.0),
        ]),
    })

    pos = portfolio_service.refresh()["positions"][0]
    assert pos["entry_price"] == 100.0
    assert pos["entry_date"] == "2025-06-02"      # rewritten to the real entry day
    assert "原始備註" in pos["note"]               # original note preserved
    assert "順延至 2025-06-02" in pos["note"]      # shift is annotated
    assert pos["return_pct"] == pytest.approx(4.0)


# ---------------------------------------------------------------------------
# A symbol with no data is skipped without failing the batch.
# ---------------------------------------------------------------------------

def test_refresh_skips_symbol_without_data_but_updates_the_rest(portfolio_db, monkeypatch):
    portfolio_service.import_positions([
        {"source": "tg", "symbol": "GOOD", "market": "us",
         "entry_date": "2025-06-02", "entry_price": 100.0},
        {"source": "tg", "symbol": "NODATA", "market": "us",
         "entry_date": "2025-06-02", "note": "保持原狀"},
    ])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "GOOD": _df([("2025-06-02", 101.0, 99.0, 100.0), ("2025-06-03", 111.0, 104.0, 110.0)]),
        # "NODATA" intentionally absent -> provider returns None for it.
    })

    snap = portfolio_service.refresh()
    good = next(p for p in snap["positions"] if p["symbol"] == "GOOD")
    nodata = next(p for p in snap["positions"] if p["symbol"] == "NODATA")

    assert snap["missing_symbols"] == ["NODATA"]
    assert good["last_price"] == 110.0
    assert good["return_pct"] == pytest.approx(10.0)
    # Untouched: still open, nothing backfilled, note intact.
    assert nodata["status"] == "open"
    assert nodata["entry_price"] is None
    assert nodata["last_price"] is None
    assert nodata["return_pct"] is None
    assert nodata["note"] == "保持原狀"


# ---------------------------------------------------------------------------
# Summary math (hand-computed): equal-weight avg, win rate, vs SPY, by_source.
# ---------------------------------------------------------------------------

def test_snapshot_summary_numbers_are_hand_checked(portfolio_db):
    portfolio_service.import_positions([
        {"source": "tg", "symbol": "AAPL", "market": "us", "entry_date": "2025-06-02"},
        {"source": "tg", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02"},
        {"source": "xx", "symbol": "BTC-USD", "market": "crypto", "entry_date": "2025-06-02"},
        {"source": "xx", "symbol": "ETH-USD", "market": "crypto", "entry_date": "2025-06-02"},
    ])
    p1, p2, p3, p4 = [row["id"] for row in portfolio_repository.list_all()]

    # p1 (tg): stopped at 95 from 100 -> -5%; SPY 500 -> 505 -> +1%
    portfolio_repository.update_market_state(
        p1, entry_price=100.0, status="stopped", exit_date="2025-06-04",
        exit_price=95.0, exit_reason="invalid", spy_entry=500.0, spy_exit=505.0,
    )
    # p2 (tg): open, 200 -> 220 -> +10%; SPY 500 -> 510 -> +2%
    portfolio_repository.update_market_state(
        p2, entry_price=200.0, last_price=220.0, last_date="2025-06-06",
        spy_entry=500.0, spy_exit=510.0,
    )
    # p3 (xx): open, 50 -> 51 -> +2%; no SPY data stored
    portfolio_repository.update_market_state(
        p3, entry_price=50.0, last_price=51.0, last_date="2025-06-06",
    )
    # p4 (xx): never refreshed -> no return; excluded from averages/win rate.

    summary = portfolio_service.snapshot()["summary"]
    assert summary["count"] == 4
    assert summary["open"] == 3
    assert summary["stopped"] == 1
    # returns: [-5, +10, +2] -> mean 7/3; wins 2 of 3
    assert summary["avg_return_pct"] == pytest.approx(7.0 / 3)
    assert summary["win_rate_pct"] == pytest.approx(200.0 / 3)
    # SPY returns: [+1, +2] -> mean 1.5; vs_spy = 7/3 - 1.5
    assert summary["avg_spy_return_pct"] == pytest.approx(1.5)
    assert summary["vs_spy_pp"] == pytest.approx(7.0 / 3 - 1.5)

    tg, xx = summary["by_source"]
    assert tg == {"source": "tg", "count": 2,
                  "avg_return_pct": pytest.approx(2.5),      # (-5 + 10) / 2
                  "win_rate_pct": pytest.approx(50.0)}
    assert xx == {"source": "xx", "count": 2,
                  "avg_return_pct": pytest.approx(2.0),      # only p3 has a return
                  "win_rate_pct": pytest.approx(100.0)}


def test_snapshot_empty_portfolio_is_all_null(portfolio_db):
    snap = portfolio_service.snapshot()
    assert snap["positions"] == []
    assert snap["refreshed_at"] is None
    assert snap["summary"] == {
        "count": 0, "open": 0, "stopped": 0, "closed": 0,
        "avg_return_pct": None, "win_rate_pct": None,
        "avg_spy_return_pct": None, "vs_spy_pp": None,
        "by_source": [],
    }


# ---------------------------------------------------------------------------
# Take-profit and short positions
# ---------------------------------------------------------------------------

_LONG = {"source": "手動", "symbol": "AAPL", "market": "us", "entry_date": "2025-06-02",
         "entry_price": 100.0, "invalid": 95.0, "target": 110.0}
_SHORT = {**_LONG, "direction": "short", "invalid": 105.0, "target": 90.0, "confirm": 97.0}
_ENTRY_DAY = ("2025-06-02", 101.0, 99.0, 100.0)


@pytest.mark.parametrize("position, later_bars, expected", [
    pytest.param(
        _LONG, [("2025-06-03", 111.0, 99.0, 109.0)],
        {"status": "closed", "exit_reason": "target", "exit_price": 110.0, "return_pct": 10.0},
        id="long reaches its target"),
    pytest.param(
        _LONG, [("2025-06-03", 111.0, 94.0, 109.0)],
        {"status": "stopped", "exit_reason": "invalid", "exit_price": 95.0, "return_pct": -5.0},
        id="stop and target on one day count as stopped"),
    pytest.param(
        _SHORT, [("2025-06-03", 106.0, 99.0, 104.0)],
        {"status": "stopped", "exit_reason": "invalid", "exit_price": 105.0, "return_pct": -5.0},
        id="short is stopped by a rise"),
    pytest.param(
        _SHORT, [("2025-06-03", 101.0, 96.0, 98.0), ("2025-06-04", 99.0, 89.0, 91.0)],
        {"status": "closed", "exit_reason": "target", "exit_price": 90.0, "return_pct": 10.0,
         "exit_date": "2025-06-04", "confirm_touched": True},
        id="short profits from a fall"),
    pytest.param(
        _SHORT, [("2025-06-03", 101.0, 97.5, 98.0)],
        {"status": "open", "exit_reason": None, "return_pct": 2.0, "confirm_touched": False},
        id="open short is marked to the last close"),
])
def test_refresh_settles_targets_and_shorts(portfolio_db, monkeypatch, position, later_bars, expected):
    portfolio_service.import_positions([position])
    _use_provider(monkeypatch, {"SPY": _SPY_DF, "AAPL": _df([_ENTRY_DAY, *later_bars])})
    pos = portfolio_service.refresh()["positions"][0]
    assert {key: pos[key] for key in expected} == {
        key: pytest.approx(value) if isinstance(value, float) else value
        for key, value in expected.items()
    }


def test_entry_day_itself_never_exits(portfolio_db, monkeypatch):
    portfolio_service.import_positions([_LONG])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF, "AAPL": _df([("2025-06-02", 120.0, 80.0, 100.0)]),
    })
    assert portfolio_service.refresh()["positions"][0]["status"] == "open"


# ---------------------------------------------------------------------------
# Adding one position by hand
# ---------------------------------------------------------------------------

def test_add_position_normalizes_symbol_and_guesses_market(client):
    resp = client.post("/api/portfolio", json={
        "source": "手動", "symbol": " 2330.tw ", "direction": "short", "entry_date": "2025-06-02",
        "entry_price": 1000.0, "invalid": 1050.0, "target": 900.0,
    })
    assert resp.status_code == 201
    pos = resp.json()["data"]
    assert (pos["symbol"], pos["market"], pos["direction"]) == ("2330.TW", "tw", "short")
    assert (pos["status"], pos["invalid"], pos["target"]) == ("open", 1050.0, 900.0)
    # Unlike an import, adding the same position again is allowed.
    assert client.post("/api/portfolio", json={
        "source": "手動", "symbol": "2330.TW", "entry_date": "2025-06-02",
    }).status_code == 201


@pytest.mark.parametrize("overrides, message", [
    ({"invalid": 101.0}, "做多時停損價(101)必須低於進場價(100)"),
    ({"target": 99.0}, "做多時進場價(100)必須低於停利價(99)"),
    ({"direction": "short", "invalid": 95.0}, "做空時進場價(100)必須低於停損價(95)"),
    ({"direction": "short", "invalid": 105.0, "target": 101.0}, "做空時停利價(101)必須低於進場價(100)"),
    ({"entry_price": None, "invalid": 95.0, "target": 90.0}, "做多時停損價(95)必須低於停利價(90)"),
    ({"entry_date": (date.today() + timedelta(days=1)).isoformat()}, "未來"),
    ({"entry_date": "2025-6-2"}, "YYYY-MM-DD"),
    ({"source": " "}, "source"),
])
def test_add_position_rejects_impossible_input(client, overrides, message):
    body = {"source": "手動", "symbol": "AAPL", "entry_date": "2025-06-02", "entry_price": 100.0}
    resp = client.post("/api/portfolio", json={**body, **overrides})
    assert resp.status_code == 400
    assert message in resp.json()["message"]
    assert client.get("/api/portfolio").json()["data"]["positions"] == []


# ---------------------------------------------------------------------------
# Closing by hand
# ---------------------------------------------------------------------------

def test_close_position_freezes_price_and_spy_window(client, monkeypatch):
    portfolio_service.import_positions([{**_LONG, "target": None, "invalid": None}])
    resp = client.post("/api/portfolio/1/close", json={"exit_price": 104.0, "exit_date": "2025-06-04"})
    assert resp.status_code == 200
    pos = resp.json()["data"]
    assert (pos["status"], pos["exit_reason"], pos["exit_date"]) == ("closed", "manual", "2025-06-04")
    assert pos["return_pct"] == pytest.approx(4.0)

    # The next refresh fills in SPY's window (06-02 -> 06-04) and leaves the exit alone.
    _use_provider(monkeypatch, {"SPY": _SPY_DF, "AAPL": _df([("2025-06-05", 200.0, 1.0, 150.0)])})
    snap = portfolio_service.refresh()
    assert snap["positions"][0]["exit_price"] == 104.0
    assert snap["summary"]["closed"] == 1 and snap["summary"]["open"] == 0
    assert snap["summary"]["avg_spy_return_pct"] == pytest.approx((502.0 / 498.0 - 1) * 100)


def test_close_position_errors(client):
    assert client.post(
        "/api/portfolio/9/close", json={"exit_price": 1.0, "exit_date": "2025-06-04"}
    ).status_code == 404

    portfolio_service.import_positions([_LONG, {**_LONG, "symbol": "MSFT", "entry_price": None}])

    def close(position_id, exit_date):
        resp = client.post(f"/api/portfolio/{position_id}/close",
                           json={"exit_price": 104.0, "exit_date": exit_date})
        return resp.status_code, resp.json()["message"]

    assert close(1, "2025-06-01") == (400, "出場日不能早於進場日,也不能是未來的日期")
    status, message = close(2, "2025-06-04")
    assert status == 400 and "還沒有進場價" in message
    assert close(1, "2025-06-04")[0] == 200
    assert close(1, "2025-06-05") == (400, "這個部位已經出場了")


# ---------------------------------------------------------------------------
# Migration: a database from before shorts and take-profits keeps its rows
# ---------------------------------------------------------------------------

def test_init_db_upgrades_an_old_positions_table(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("""CREATE TABLE positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, source TEXT NOT NULL,
            symbol TEXT NOT NULL, market TEXT NOT NULL DEFAULT 'us', entry_date TEXT NOT NULL,
            entry_price REAL, confirm REAL, invalid REAL, status TEXT NOT NULL DEFAULT 'open',
            exit_date TEXT, exit_price REAL, exit_reason TEXT, last_price REAL, last_date TEXT,
            confirm_touched INTEGER NOT NULL DEFAULT 0, note TEXT, spy_entry REAL, spy_exit REAL)""")
        conn.execute("INSERT INTO positions (created_at, source, symbol, entry_date, entry_price, last_price)"
                     " VALUES ('t', 'tg', 'AAPL', '2025-06-02', 100, 103)")
    monkeypatch.setattr(portfolio_repository, "get_settings", lambda: Settings(db_path=str(db_path)))

    portfolio_repository.init_db()
    portfolio_repository.init_db()  # and again: the upgrade runs only once

    pos = portfolio_service.snapshot()["positions"][0]
    assert (pos["direction"], pos["target"]) == ("long", None)
    assert pos["return_pct"] == pytest.approx(3.0)


# ---------------------------------------------------------------------------
# DELETE: success and 404.
# ---------------------------------------------------------------------------

def test_delete_position_then_404_on_second_delete(client):
    _import(client, [{"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02"}])
    pid = client.get("/api/portfolio").json()["data"]["positions"][0]["id"]

    resp = client.delete(f"/api/portfolio/{pid}")
    assert resp.status_code == 200
    assert resp.json()["data"] == {"deleted": pid}
    assert client.get("/api/portfolio").json()["data"]["summary"]["count"] == 0

    resp = client.delete(f"/api/portfolio/{pid}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
